# Proposta de handoff e bootstrap — para revisão humana

## Estado e limite

Proposta documental de 28/11/2026 para cumprir as ações manuais da delta OpenSpec e recuperar uma cópia para validação isolada. Não há ledger, endpoint, workflow ou helper de restauração implementado por esta proposta. Ela não autoriza acesso a host, credenciais, Drive, ativação, backup real, restauração real ou promoção do banco ativo.

## Evidência do código atual

- `/admin/platform` apresenta o estado local persistido. A leitura `GET` não chama Restic/Rclone nem consulta o destino.
- `GlobalPostgreSQLBackupRun` (`backend/app/auth.py`) é um recibo sanitizado com unicidade por `scheduled_day`, estados `running/validated/failed/unknown` e metadados de cópia/retenção. Ele não representa pedidos manuais de verificação ou restauração com alvos distintos.
- `process_scheduled_global_postgresql_backup` usa o worker existente, `GLOBAL_POSTGRESQL_BACKUP_ENABLED` e um advisory lock PostgreSQL global. `run_cycle` chama esse trabalho no fim da cadeia de jobs existentes, portanto somente quando os anteriores não trabalharam. Não há hoje claim durável de intenção iniciada na UI.
- `production-app-handoff-recovery` usa SSH protegido, gates de SHA/CI, `production-preflight`/fingerprint e environment `production`, mas seus modos validam revisão/saúde do DB e HTTPS. Não serve como bootstrap quando o PostgreSQL está indisponível e não executa Restic/`pg_restore`.

## Proposta A — handoff manual UI → worker existente

1. Para as ações de handoff, a UI autenticada oferece somente três opções enum: `create_backup`, `verify_latest` e `prepare_restore`. Requer `PlatformOwner`, reautenticação/auditoria para a ação sensível; o payload não aceita remote, caminho, executável, opção, ID arbitrário de snapshot ou segredo. O endpoint apenas registra a solicitação; nunca executa subprocesso no request HTTP.
2. Em transação única, o backend grava uma intenção durável de ação e evento de auditoria sanitizado. Um UUID de idempotência fornecido pelo cliente tem restrição única por proprietário/ação; reenvio devolve a intenção já registrada. Responde `requested` com identificador público da solicitação, sem afirmar que o worker executou ou que o destino está disponível. O ledger não carrega configuração secreta.
3. O worker já existente reivindica intenções por atualização condicional de `requested` para `running`; duas instâncias não podem reivindicar a mesma intenção. As operações de backup/verificação/restauração usam o advisory lock global já existente e a execução sempre chama o helper fixo. Não se cria broker, scheduler ou worker adicional.
4. `create_backup` usa a regra diária global já aprovada. Uma chave de idempotência repetida retorna a mesma intenção/recibo; a tentativa diária `running`, `validated` ou `unknown` bloqueia uma segunda criação. `verify_latest` resolve o alvo apenas do recibo local validado e inclui esse alvo na chave idempotente; a UI não escolhe snapshot arbitrário.
5. `prepare_restore` prepara somente restauração de snapshot validado em um alvo isolado provisionado pelo procedimento fixo; nenhum endpoint comum pode apontar a aplicação ao alvo. A escolha de snapshot anterior ou alvo especial exige entrada allowlisted e decisão de produto específica, ainda não determinada.
6. O recibo da ação distingue `requested`, `running`, `validated`, `failed` e `unknown`, com código de erro estático/sanitizado. Se o worker perder confirmação após iniciar subprocesso, mantém `unknown`; não repete automaticamente nem libera outra operação conflitante. A reconciliação e eventual nova tentativa exigem uma ação explícita e evidência verificável. A transição terminal guarda instante, tipo de ação e relação com o recibo de backup/restore, sem saída bruta.
7. Falha antes do subprocesso pode ser classificada `failed` somente quando o efeito externo é provadamente inexistente. Resultado incerto preserva recibo e artefatos; a UI não converte ausência de observação em falha nem sucesso.

**Alternativas para decisão:** manter o recibo diário e criar ledger estreito para operações manuais (recomendado, pois a unicidade por dia não representa validação/restauração), versus ampliar `global_postgresql_backup_run` com campos de tipo/alvo e rever seu contrato. Ambas preservam a fila/ciclo/worker existente; nenhuma deve ser implementada antes da revisão humana.

## Proposta B — bootstrap protegido para PostgreSQL indisponível

Recomenda-se um workflow protegido dedicado, disparável somente a partir de `main`, em vez de ampliar `production-app-handoff-recovery`: a recuperação de API/web consulta o DB recuperado e HTTPS, criando dependência circular quando o PostgreSQL está fora.

1. Um job de evidência exige CI verde do SHA exato. O preflight somente de leitura coleta fingerprint/estado do host por SSH fixo e protegido; um job separado aguarda a aprovação do environment `production`. O fluxo reutiliza os controles e secrets já existentes, sem SSH ad hoc.
2. Inputs são enums/valores allowlisted. O repositório Restic, senha, arquivo de configuração Rclone, binários e destino vêm somente de configuração protegida no runtime, nunca do formulário. Seleção do snapshot precisa ser validada contra a identidade/tag global e integridade do repositório; não aceitar caminho ou comando livre.
3. O helper fixo inicia PostgreSQL em alvo temporário isolado, sem publicação de porta nem conexão a redes/API/workers da aplicação; prepara somente roles/extensões explicitamente provisionadas; executa `restic check`/readback, `pg_restore --exit-on-error` e valida o schema/dados de prova antes de emitir recibo sanitizado com SHA, ID do snapshot, versão/schema e resultado.
4. A operação não troca `DATABASE_URL`, serviço ou referência ativa, não pausa/reinicia containers de terceiros e não inicia workers. Falha deixa o banco ativo intocado e preserva snapshot, alvo/recibo e diagnósticos sanitizados. Remoção posterior do alvo só pode ocorrer para identidade/labels da mesma execução comprovadas e por operação separada; falha de identidade conserva o alvo e requer recuperação manual.
5. O workflow em host alcançável cobre somente DB indisponível com o host/configuração protegida acessíveis. Perda total do host continua sem bootstrap automático até que haja infraestrutura substituta provisionada e destino/configuração/chave acessíveis independentemente do host. Este ensaio de novo servidor foi adiado pelo proprietário para depois do lançamento comercial.

## Decisões/gates que permanecem abertos

- Revisar/aprovar ledger separado versus extensão do recibo; a recomendação é ledger separado, com o worker existente.
- Definir iniciador e aprovador do handoff e se há controle dual; reautenticação do `PlatformOwner` e auditoria continuam obrigatórias.
- Aprovar a regra operacional de reconciliação e repetição explícita depois de `unknown`; retry automático continua vedado.
- Definir seleção de cópia anterior, provisionamento/capacidade/vida útil do alvo isolado, preservação pós-falha e limpeza segura.
- Definir provisionamento declarativo de roles/extensões/ACLs, identidade do helper e custódia protegida da chave/configuração.
- Aprovar separadamente qualquer promoção/rollback do DB ativo; a proposta de bootstrap nunca promove.

Até essas decisões, tasks 1.4, 3.1 e 3.2 permanecem abertas. Aprovação documental não substitui revisão da PR, CI da main do SHA exato nem autorização operacional.

## Gate futuro de promoção/rollback — task 4.3

Este fluxo é deliberadamente separado do restore isolado e não está autorizado nem implementado nesta PR. A aprovação do environment usado para um restore isolado não autoriza trocar o banco ativo.

**Pré-condições para sequer apresentar uma promoção:** autorização operacional específica do proprietário; CI verde do SHA exato da aplicação; novo preflight somente leitura; recibo validado do snapshot e do restore isolado; compatibilidade comprovada entre release, versão PostgreSQL, schema/Alembic, extensões e roles; instância saudável anterior identificada e preservada; plano de impacto zero que registre SHA/imagens, serviços/containers, schema, destino, portas publicadas/subdomínio, capacidade e referência de rollback. Filas e operações externas também devem ter plano explícito de reconciliação antes de workers retomarem.

**Sequência candidata:** (1) coletar inventário atual pelo canal protegido; (2) confirmar a cópia ativa saudável e a referência de retorno compatível; (3) validar novamente a cópia em alvo isolado; (4) apresentar inventário, impacto e rollback para aprovação humana específica da promoção; (5) somente então admitir uma operação fixa via canal protegido; (6) executar smoke/compatibilidade do SHA aprovado e manter a referência anterior íntegra até aceite final. Um restore isolado ou aprovação de environment, isoladamente, não satisfaz a etapa 4.

**Bloqueio fail-closed:** se faltar autorização, fingerprint/inventário atual, SHA/CI exatos, compatibilidade, referência saudável anterior ou plano de impacto zero, não alterar serviço, `DATABASE_URL`, porta, DNS ou volume; não ativar workers e não remover snapshots, alvo ou referência anterior. Registrar a condição sanitizada e parar antes do primeiro write. Se a promoção falhar e não for possível provar um rollback compatível, preservar o estado observado e ambas as referências para recuperação manual; não improvisar downgrade de schema ou substituição.

**Decisões humanas ainda necessárias:** qual teste/critério autoriza o aceite da promoção; quem inicia e quem aprova, incluindo eventual controle dual; como tratar escritas que ocorram após o snapshot; e qual mecanismo/teste torna o rollback compatível quando o schema já avançou. Sem essas decisões, a proposta só define condições de bloqueio e preservação, não garante RTO nem recuperação ativa.
