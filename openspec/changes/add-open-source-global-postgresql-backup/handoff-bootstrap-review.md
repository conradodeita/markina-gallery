# Handoff manual aprovado e bootstrap protegido proposto

## Estado e limite

O proprietário aprovou em 28/11/2026 a Proposta A para implementação local: ações manuais na Plataforma, somente `PlatformOwner` inicia/aprova após reautenticação, auditoria, ledger separado, worker existente, idempotência, sem retry automático após `unknown` e restauração somente isolada, sem promoção. A implementação local do handoff está nesta worktree e tem validação sintética focada; ainda não foi publicada/mesclada nem aplicada por migration no runtime. A aprovação não autoriza acesso a host, credenciais, Drive, ativação, backup real, restauração operacional ou promoção do banco ativo.

## Evidência do código atual

- `/admin/platform` apresenta recibos locais e oferece as três ações fixas. A leitura `GET` busca apenas o ledger PostgreSQL; não chama Restic/Rclone nem consulta o destino. A UI reautentica cada solicitação, não aceita remote/caminho/snapshot/segredo, mostra estados sanitizados e não repete automaticamente `unknown`.
- `GlobalPostgreSQLBackupRun` (`backend/app/auth.py`) continua sendo o recibo diário sanitizado, único por `scheduled_day`. `GlobalPostgreSQLBackupOperation` é o ledger global separado para ações manuais, sem `tenant_id`, com estados e vínculo explícito de tentativas; a migration aditiva `20261128_0129` ainda não foi aplicada no runtime.
- `POST /admin/platform/console/global-postgresql-backup/operations` somente autentica/reautentica, audita e grava a intenção idempotente; não inicia subprocesso no request. `GET` serializa campos allowlisted. O worker existente reivindica `requested` por compare-and-set e usa o mesmo advisory lock global do ciclo diário.
- `process_scheduled_global_postgresql_backup` continua sujeito a `GLOBAL_POSTGRESQL_BACKUP_ENABLED` e executado depois das filas de maior prioridade. `create_backup` reutiliza o recibo diário; `verify_latest` relê a cópia apontada pelo recibo validado. `prepare_restore` retorna `unavailable` sanitizado sem subprocesso enquanto não existir alvo isolado fixo e verificável; restauração integrada e recibo durável de restore não estão implementados.
- `production-app-handoff-recovery` usa SSH protegido, gates de SHA/CI, `production-preflight`/fingerprint e environment `production`, mas seus modos validam revisão/saúde do DB e HTTPS. Não serve como bootstrap quando o PostgreSQL está indisponível e não executa Restic/`pg_restore`.

## Proposta A — handoff manual UI → worker existente (aprovada)

1. Para as ações de handoff, a UI autenticada oferece somente três opções enum: `create_backup`, `verify_latest` e `prepare_restore`. Requer `PlatformOwner`, reautenticação/auditoria para a ação sensível; o payload não aceita remote, caminho, executável, opção, ID arbitrário de snapshot ou segredo. O endpoint apenas registra a solicitação; nunca executa subprocesso no request HTTP.
2. Em transação única, o backend grava uma intenção durável de ação e evento de auditoria sanitizado. Um UUID de idempotência fornecido pelo cliente tem restrição única por proprietário/ação; reenvio devolve a intenção já registrada. Responde `requested` com identificador público da solicitação, sem afirmar que o worker executou ou que o destino está disponível. O ledger não carrega configuração secreta.
3. O worker já existente reivindica intenções por atualização condicional de `requested` para `running`; duas instâncias não podem reivindicar a mesma intenção. As operações de backup/verificação/restauração usam o advisory lock global já existente e a execução sempre chama o helper fixo. Não se cria broker, scheduler ou worker adicional.
4. `create_backup` usa a regra diária global já aprovada. Uma chave de idempotência repetida retorna a mesma intenção/recibo; a tentativa diária `running`, `validated` ou `unknown` bloqueia uma segunda criação. `verify_latest` resolve o alvo apenas do recibo local validado e inclui esse alvo na chave idempotente; a UI não escolhe snapshot arbitrário.
5. `prepare_restore` prepara somente restauração do snapshot validado mais recente em um alvo isolado provisionado pelo procedimento fixo; nenhum endpoint comum pode apontar a aplicação ao alvo. Enquanto não houver alvo fixo, provisionado e verificável, o worker registra `unavailable` com código sanitizado e não inicia subprocesso. A escolha de snapshot anterior ou alvo especial exige entrada allowlisted e decisão de produto específica, ainda não determinada.
6. O recibo da ação distingue `requested`, `running`, `validated`, `failed` e `unknown`, com código de erro estático/sanitizado. Se o worker perder confirmação após iniciar subprocesso, mantém `unknown`; não repete automaticamente nem libera outra operação conflitante. A reconciliação e eventual nova tentativa exigem uma ação explícita e evidência verificável. A transição terminal guarda instante, tipo de ação e relação com o recibo de backup/restore, sem saída bruta.
7. Falha antes do subprocesso pode ser classificada `failed` somente quando o efeito externo é provadamente inexistente. Resultado incerto preserva recibo e artefatos; a UI não converte ausência de observação em falha nem sucesso.

**Decisão do proprietário — 28/11/2026:** usar ledger global estreito, separado de pedidos e do recibo diário, com o worker existente. A Plataforma exige `PlatformOwner`, reautenticação e auditoria. As três ações são `create_backup`, `verify_latest` e `prepare_restore`; a última restaura apenas a cópia validada mais recente em alvo isolado. `unknown` não gera repetição automática; nova solicitação explícita usa identidade própria, sem sobrescrever recibo anterior. Não se cria broker, fila ou worker adicional.

## Proposta B — bootstrap protegido para PostgreSQL indisponível

Recomenda-se um workflow protegido dedicado, disparável somente a partir de `main`, em vez de ampliar `production-app-handoff-recovery`: a recuperação de API/web consulta o DB recuperado e HTTPS, criando dependência circular quando o PostgreSQL está fora.

1. Um job de evidência exige CI verde do SHA exato. O preflight somente de leitura coleta fingerprint/estado do host por SSH fixo e protegido; um job separado aguarda a aprovação do environment `production`. O fluxo reutiliza os controles e secrets já existentes, sem SSH ad hoc.
2. Inputs são enums/valores allowlisted. O repositório Restic, senha, arquivo de configuração Rclone, binários e destino vêm somente de configuração protegida no runtime, nunca do formulário. Seleção do snapshot precisa ser validada contra a identidade/tag global e integridade do repositório; não aceitar caminho ou comando livre.
3. O helper fixo inicia PostgreSQL em alvo temporário isolado, sem publicação de porta nem conexão a redes/API/workers da aplicação; prepara somente roles/extensões explicitamente provisionadas; executa `restic check`/readback, `pg_restore --exit-on-error` e valida o schema/dados de prova antes de emitir recibo sanitizado com SHA, ID do snapshot, versão/schema e resultado.
4. A operação não troca `DATABASE_URL`, serviço ou referência ativa, não pausa/reinicia containers de terceiros e não inicia workers. O banco ativo permanece intocado. Ao fechar um ensaio, em sucesso, falha, `unknown` ou cancelamento, remove-se imediatamente todo recurso temporário próprio identificado e todos os recibos/diagnósticos temporários de teste; só permanece a evidência agregada sanitizada da change. Recibos e ledger operacionais necessários a status, auditoria, retenção e recuperação não são artefatos de teste e permanecem. A falha de identidade/limpeza impede iniciar no host; se a limpeza pós-provisionamento não puder ser demonstrada em todos os caminhos, usa-se local/CI.
5. O workflow em host alcançável cobre somente DB indisponível com o host/configuração protegida acessíveis. Perda total do host continua sem bootstrap automático até que haja infraestrutura substituta provisionada e destino/configuração/chave acessíveis independentemente do host. Este ensaio de novo servidor foi adiado pelo proprietário para depois do lançamento comercial.

## Decisões/gates que permanecem abertos

- A Proposta A está aprovada para implementação local. A task 3.1 foi validada localmente; a 3.2 permanece aberta para fechar o fluxo do worker e sua integração completa com restore isolado. Nenhuma operação remota decorre dessa decisão.
- A Proposta B de bootstrap quando SaaS/DB estiver indisponível ainda não está implementada nem autorizada operacionalmente; exige workflow protegido independente e revisão própria.
- Provisionamento, limites de CPU/memória/armazenamento e vida útil do alvo isolado dependem de inventário de capacidade e autorização operacional específica.
- Roles, extensões, ownership e ACLs do runtime continuam sem inventário/provisionamento confirmado na task 1.1.
- A custódia tem duas localidades escolhidas pelo proprietário; a proteção da cópia no Drive e a recuperação segura sem revelar segredos ainda precisam de prova.
- Promoção/rollback do banco ativo continua gate humano e operacional separado; nenhuma parte deste handoff promove o banco.

A aprovação documental não substitui revisão da PR, CI da main do SHA exato, inventário protegido ou autorização operacional.

## Gate futuro de promoção/rollback — task 4.3

Este fluxo é deliberadamente separado do restore isolado e não está autorizado nem implementado nesta PR. A aprovação do environment usado para um restore isolado não autoriza trocar o banco ativo.

**Pré-condições para sequer apresentar uma promoção:** autorização operacional específica do proprietário; CI verde do SHA exato da aplicação; novo preflight somente leitura; recibo validado do snapshot e do restore isolado; compatibilidade comprovada entre release, versão PostgreSQL, schema/Alembic, extensões e roles; instância saudável anterior identificada e preservada; plano de impacto zero que registre SHA/imagens, serviços/containers, schema, destino, portas publicadas/subdomínio, capacidade e referência de rollback. Filas e operações externas também devem ter plano explícito de reconciliação antes de workers retomarem.

**Sequência candidata:** (1) coletar inventário atual pelo canal protegido; (2) confirmar a cópia ativa saudável e a referência de retorno compatível; (3) validar novamente a cópia em alvo isolado; (4) apresentar inventário, impacto e rollback para aprovação humana específica da promoção; (5) somente então admitir uma operação fixa via canal protegido; (6) executar smoke/compatibilidade do SHA aprovado e manter a referência anterior íntegra até aceite final. Um restore isolado ou aprovação de environment, isoladamente, não satisfaz a etapa 4.

**Bloqueio fail-closed:** se faltar autorização, fingerprint/inventário atual, SHA/CI exatos, compatibilidade, referência saudável anterior ou plano de impacto zero, não alterar serviço, `DATABASE_URL`, porta, DNS ou volume; não ativar workers e não remover snapshots, alvo ou referência anterior. Registrar a condição sanitizada e parar antes do primeiro write. Se a promoção falhar e não for possível provar um rollback compatível, preservar o estado observado e ambas as referências para recuperação manual; não improvisar downgrade de schema ou substituição.

**Decisões humanas ainda necessárias:** qual teste/critério autoriza o aceite da promoção; quem inicia e quem aprova, incluindo eventual controle dual; como tratar escritas que ocorram após o snapshot; e qual mecanismo/teste torna o rollback compatível quando o schema já avançou. Sem essas decisões, a proposta só define condições de bloqueio e preservação, não garante RTO nem recuperação ativa.

## Ensaio sintético temporário no host operacional — proposto e bloqueado

Em 28/11/2026 o proprietário manifestou preferência por executar o primeiro ensaio de PostgreSQL temporário no próprio host, mas somente após inventário de capacidade/impacto de leitura e autorização operacional específica antes de provisionar. A prova local anterior não demonstra que isso seja seguro nem recuperação após perda total do host.

### Inventário somente de leitura disponível

- `production-app-compose-bridge-install.yml` oferece `support-inventory` e `backup-retirement-inventory` pelo environment `production`; o workflow exige main e evidência de CI do SHA exato. O primeiro relata estado/diagnóstico dos diretórios de suporte. O segundo inspeciona runtime/config/state do backup legado, unidades, saúde e identidade do conjunto de containers; sua saída não mede CPU, memória disponível, espaço/inodes no Docker root nem capacidade PostgreSQL para um ensaio temporário.
- `production-app-handoff-recovery.yml` oferece `diagnose` pelo environment `production-preflight`, mas o contrato inventaria a recuperação API/web e seus fingerprints; não é inventário de capacidade para PostgreSQL.
- Nenhum destes contratos cobre os limites necessários para aprovar o ensaio. Não foi despachado workflow nem houve acesso ao host nesta revisão; estado/capacidade atuais permanecem desconhecidos.

### Proposta de preflight e limpeza

Antes de provisionar, um canal protegido deverá emitir apenas um resumo sanitizado de memória/CPU disponíveis, espaço e inodes do Docker root, containers/volumes/redes/portas em uso, versão/saúde e limites do PostgreSQL, tamanho temporário previsto, isolamento e método de limpeza. O preflight é somente leitura, usa SHA/CI exatos e aprovação do environment, e falha fechado se não comprovar os campos ou se a margem de impacto for insuficiente.

Cada tentativa usa um ID novo e labels fixos próprios para todo container, rede, volume, arquivo, dump, repositório e recibo temporário. O teste não publica porta, não usa a rede da aplicação, banco ativo, volume preexistente, segredo/configuração operacional ou destino Drive. Antes de iniciar, o fluxo deve demonstrar limpeza determinística após sucesso, falha parcial, estado incerto e cancelamento. O ensaio captura somente um resumo sanitizado para a evidência da change; depois de validado e fechado, remove imediatamente banco, containers, redes, volumes, arquivos, dumps, canários, repositório e todos os recibos/diagnósticos temporários de teste próprios, confirmando ausência e sem tocar em recursos de terceiros. Nenhum recibo de teste é promovido ao ledger operacional ou mantido após o fechamento. Recibos e ledger operacionais estritamente necessários a status, auditoria, retenção e recuperação permanecem. Reteste recebe ID e recibo temporários novos, vinculados ao anterior durante a execução, sem sobrescrever nem converter falha em sucesso; ambos são removidos após o fechamento. Se a identidade ou a limpeza não puder ser garantida em qualquer estado, o ensaio não começa no servidor e segue em ambiente local/CI isolado.

Esta proposta não foi executada. O ensaio de reconstrução completa de um servidor novo continua adiado para depois do lançamento comercial e não prova failover automático.
