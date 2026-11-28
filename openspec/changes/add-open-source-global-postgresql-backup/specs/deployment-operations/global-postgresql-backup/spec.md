# Spec Delta

## Purpose

Define o comportamento de cópia cifrada e recuperação verificável do PostgreSQL global do Pick-your-Pic, separado dos bytes de mídia e dos provedores de arquivo frio.

## ADDED Requirements

### Requirement: Cópia global coerente do PostgreSQL
O sistema SHALL criar snapshots consistentes da base PostgreSQL da aplicação, incluindo dados e relações de todos os fotógrafos. A cópia MUST NOT ser apresentada como cópia dos bytes de mídia ou dos arquivos de segredo do host.

#### Scenario: Snapshot global concluído
- **WHEN** uma cópia é concluída
- **THEN** o recibo identifica um ponto consistente da base global e não afirma que fotos, volumes de mídia ou arquivos `.env` foram copiados

### Requirement: Repositório global cifrado e isolado
Antes de sair do host, o conteúdo da cópia SHALL ser cifrado. Repositório, identidade, raiz e chave do backup PostgreSQL SHALL permanecer separados dos usados para arquivo frio de mídia e SHALL NOT depender de credenciais do Google Workspace aposentado.

#### Scenario: Publicação cifrada
- **WHEN** dados da cópia são enviados ao destino configurado
- **THEN** o payload do dump não sai em claro e falhas de configuração ou de autorização não expõem dump, chave ou segredo

### Requirement: Estado de cópia validado
O sistema SHALL distinguir cópia em execução, concluída, validada, falha e estado desconhecido. Somente uma cópia com evidência íntegra SHALL ser apresentada como validada ou elegível para retenção.

#### Scenario: Resultado remoto incerto
- **WHEN** o processo termina sem confirmação verificável do destino ou da integridade
- **THEN** o estado permanece desconhecido ou indisponível e a cópia não é tratada como validada

### Requirement: Recibos de backup preservados em inventários e reset
O registro global de tentativas `global_postgresql_backup_run` SHALL ser preservado pelas políticas existentes de inventário de limpeza e reset do proprietário. O reset MUST manter essas evidências sem expor linhas, IDs, snapshots ou erros no resumo e MUST NOT consultar nem alterar o repositório Restic/Rclone.

#### Scenario: Inventário e reset mantêm o histórico global
- **WHEN** as políticas de manutenção inspecionam o banco ou executam o reset permitido
- **THEN** o inventário conta `global_postgresql_backup_run` como preservado e o reset mantém os recibos existentes, sem disparar backup, restore, consulta remota ou remoção de snapshot

### Requirement: Recibo de backup tem propriedade global
`global_postgresql_backup_run` SHALL permanecer propriedade global do proprietário e MUST NOT receber `tenant_id` fictício. Sua consulta continua restrita ao Console do proprietário.

#### Scenario: Catálogo mantém o recibo fora do escopo tenant
- **WHEN** a migration e os modelos classificam `global_postgresql_backup_run` no esquema de propriedade
- **THEN** a tabela permanece global e sem coluna `tenant_id`, sem alterar o escopo de autorização do Console

### Requirement: Ledger de operações global preservado
`global_postgresql_backup_operation` SHALL ser classificado como estado global do proprietário, sem `tenant_id`, e preservado nas políticas existentes de inventário de limpeza e reset do proprietário.

#### Scenario: Limpeza preserva operações manuais
- **WHEN** as políticas permitidas de limpeza ou reset inspecionam o schema
- **THEN** classificam o ledger global como preservado e não apagam operações/auditoria necessárias à recuperação

### Requirement: Recuperação global isolada
O sistema SHALL restaurar uma cópia em alvo isolado e verificar sua integridade antes de apresentar a recuperação como validada. A recuperação MUST NOT substituir automaticamente o banco ativo.

#### Scenario: Restauração isolada aprovada
- **WHEN** uma cópia selecionada é restaurada e a verificação definida passa
- **THEN** o resultado registra o alvo isolado, a cópia de origem e a evidência de verificação sem modificar o banco ativo

### Requirement: Seleção offline da cópia global validada
O workflow dedicado SHALL localizar a cópia validada sem consultar o banco da aplicação. O backup SHALL persistir, após readback íntegro, um marcador operacional sanitizado fora do repositório Restic; o marcador SHALL conter ID do snapshot, nome fixo do archive, tamanho e SHA-256.

#### Scenario: Última cópia global sem marcador válido
- **WHEN** o snapshot global mais recente não corresponde ao marcador validado ou o readback/checksum falha
- **THEN** a recuperação falha sem fallback para snapshot anterior e sem apresentar sucesso

### Requirement: Alvo isolado efêmero com cleanup verificado
O restore SHALL usar somente PostgreSQL temporário sem rede, porta publicada, volume/mount preexistente, conexão ao banco ativo ou worker. Todas as chamadas Docker SHALL fixar o socket local `unix:///var/run/docker.sock` e MUST NOT herdar `DOCKER_HOST`/`DOCKER_CONTEXT` remotos. Após sucesso, falha ou cancelamento, SHALL remover os recursos e recibos temporários próprios e verificar sua ausência; sem prova de cleanup, o workflow falha fechado.

#### Scenario: Cleanup após erro ou cancelamento
- **WHEN** uma etapa do restore falha ou o workflow é cancelado
- **THEN** o canal tenta cleanup delimitado pela identidade da execução e registra somente resultado sanitizado; recursos não identificáveis impedem ensaio no host

#### Scenario: Contexto Docker remoto herdado
- **WHEN** o ambiente contém um contexto/endpoint Docker remoto ou o socket local não está disponível
- **THEN** o helper força o socket local, não consulta o daemon remoto e falha sanitizado antes de criar ou remover containers se não puder acessar o socket fixo

### Requirement: Recibo operacional mínimo da recuperação
O workflow SHALL preservar somente resultado, auditoria e cleanup sanitizados fora do banco da aplicação. MUST NOT persistir dump, dados restaurados, stdout/stderr bruto, credenciais ou recibos temporários de ensaio.

#### Scenario: Restore isolado concluído
- **WHEN** a validação termina e os recursos temporários foram removidos
- **THEN** permanece somente o registro operacional mínimo da execução e não há alvo PostgreSQL de teste

### Requirement: Promoção para produção protegida
Substituir ou promover o banco global de produção SHALL exigir inventário atualizado, plano de impacto/rollback e autorização operacional específica, separados da ação de iniciar ou validar uma cópia.

#### Scenario: Promoção sem gate operacional
- **WHEN** uma recuperação validada ainda não tem autorização específica de produção
- **THEN** o sistema preserva o banco ativo, remove o alvo temporário após os checks e mantém apenas o recibo operacional sanitizado

### Requirement: Retenção sem descarte prematuro
Para o backup global PostgreSQL, o sistema SHALL manter somente o snapshot mais recente após validação e recibo durável. MUST NOT esquecer nem podar snapshots antes dessa confirmação. Cada recibo SHALL persistir `retention_status` (`unknown`, `pending`, `complete` ou `failed`); `pending` precede qualquer remoção e `complete` exige confirmação final do único alvo restante. A política é diária, separada da mídia fria, e não define RPO/RTO.

#### Scenario: Nova cópia global validada
- **WHEN** o snapshot recém-criado foi relido integralmente, seu hash/tamanho conferem e o recibo durável está `validated`
- **THEN** o sistema confirma que esse ID permanece no repositório e remove somente snapshots globais PostgreSQL anteriores, preservando o novo snapshot

#### Scenario: Cópia nova falha ou fica incerta
- **WHEN** criação, readback, verificação ou persistência do recibo falha ou termina incerta
- **THEN** o sistema não executa `forget` nem `prune` e preserva a última cópia global validada

#### Scenario: Retenção falha ou não pode ser confirmada
- **WHEN** a remoção de snapshots anteriores ou sua verificação pós-operação falha
- **THEN** o sistema mantém o snapshot recém-validado quando ele continua verificável, persiste `retention_status=failed` e um código sanitizado de retenção; se o snapshot validado não puder mais ser confirmado, o status da cópia passa a desconhecido

#### Scenario: Processo interrompido durante a retenção
- **WHEN** o processo é interrompido depois do recibo validado e antes da confirmação final da retenção
- **THEN** o recibo permanece com `retention_status=pending`, sem apresentar a retenção como concluída

#### Scenario: Outro conjunto de snapshots no repositório
- **WHEN** a listagem encontra snapshots sem a identidade exclusiva `global-postgresql` ou o alvo validado não pode ser identificado sem ambiguidade
- **THEN** o sistema falha fechado sem remover snapshots

### Requirement: Separação por identidade de provider de mídia
O backup e a restauração PostgreSQL SHALL preservar referências e metadados de mídia, incluindo a identidade de provider presente no catálogo, sem migrar, converter ou excluir objetos remotos. Drive legado permanece no Drive; novos objetos Rclone de mídia têm identidade explícita conforme o contrato de armazenamento de mídia.

#### Scenario: Restauração do catálogo com mídia em providers distintos
- **WHEN** a base global é restaurada e contém referências a objetos Drive existentes e objetos Rclone novos
- **THEN** as referências mantêm suas identidades originais e nenhum objeto remoto é movido, convertido ou excluído pela recuperação do banco

### Requirement: Retomada controlada após restauração
A restauração global MUST NOT reproduzir automaticamente mensagens ou efeitos externos. Workers SHALL permanecer pausados até que filas e operações duráveis afetadas sejam reconciliadas.

#### Scenario: Fila não incluída na cópia
- **WHEN** o PostgreSQL é restaurado sem o estado Redis correspondente
- **THEN** a aplicação não reexecuta operações de mídia ou cobrança e exige reconciliação antes de liberar workers

### Requirement: Agendamento diário protegido e desligado por padrão
O worker existente SHALL tentar uma cópia global no máximo uma vez por data UTC, somente depois das tarefas/filas de maior prioridade. O agendamento MUST permanecer desabilitado salvo configuração explícita `GLOBAL_POSTGRESQL_BACKUP_ENABLED=true`. A reivindicação SHALL ser protegida por chave única por data e advisory lock de sessão PostgreSQL; uma execução interrompida ou com resultado remoto incerto MUST ser registrada como `unknown` e não repetida na mesma data.

#### Scenario: Configuração ausente ou desligada
- **WHEN** `GLOBAL_POSTGRESQL_BACKUP_ENABLED` estiver ausente ou não for `true`
- **THEN** o worker não reivindica uma execução, não chama Restic/Rclone e não grava um recibo

#### Scenario: Workers concorrentes no mesmo dia
- **WHEN** mais de um worker chega à etapa diária ao mesmo tempo
- **THEN** somente um adquire o advisory lock e reivindica a data; os demais não iniciam uma segunda cópia

#### Scenario: Execução interrompida ou incerta
- **WHEN** uma linha diária permanecer `running` após a retomada do lock, ou uma cópia iniciada não produzir recibo validado
- **THEN** o estado passa a `unknown`, erros permanecem sanitizados e não há nova tentativa automática nesse dia

#### Scenario: Worker tem trabalho prioritário
- **WHEN** uma fila/tarefa existente do worker indica trabalho
- **THEN** a tentativa diária permanece como última operação de menor prioridade no ciclo

### Requirement: Ledger global idempotente de handoff
As ações fixas de handoff SHALL usar ledger global separado do ledger de pedidos e do recibo diário, sem `tenant_id`. O worker SHALL reivindicar cada solicitação condicionalmente. Reenvio do mesmo ator/ação/chave de idempotência SHALL retornar o registro existente.

#### Scenario: Solicitação duplicada
- **WHEN** o mesmo ator reenvia a mesma ação com a mesma chave idempotente
- **THEN** o backend retorna o registro existente sem criar execução ou efeito externo duplicado

#### Scenario: Workers concorrentes
- **WHEN** dois workers tentam reivindicar a mesma solicitação pendente
- **THEN** somente um altera o estado de `requested` para `running` e executa a ação

### Requirement: Estados terminais de operações globais
O ledger SHALL aceitar somente `requested`, `running`, `validated`, `failed`, `unknown` e `unavailable`, com códigos de erro sanitizados. `unknown` MUST NOT repetir automaticamente; uma nova tentativa explícita SHALL usar ID próprio e manter vínculo ao resultado anterior.

#### Scenario: Ação termina em estado incerto
- **WHEN** a confirmação de uma ação se perde após o início do subprocesso
- **THEN** o recibo permanece `unknown`, nenhuma repetição automática ocorre e nova solicitação exige ação explícita com ID próprio

#### Scenario: Restauração manual isolada
- **WHEN** `prepare_restore` restaura a cópia validada mais recente
- **THEN** usa somente o alvo isolado fixo e não altera nem aponta a aplicação ao banco ativo

#### Scenario: Alvo isolado indisponível
- **WHEN** o worker recebe `prepare_restore` sem um alvo isolado fixo, provisionado e verificável
- **THEN** registra `unavailable` com código sanitizado, não inicia subprocesso e mantém o banco ativo intacto

### Requirement: Inventário de capacidade pelo canal protegido
A operação de capacidade SHALL ser manual e allowlisted no canal protegido existente, somente em `main` com CI verde do SHA exato e environment de produção aprovado. MUST NOT receber alvo/credencial nem criar, reiniciar, reservar ou remover recursos.

#### Scenario: Coletar capacidade no canal protegido
- **WHEN** o proprietário executa o modo allowlisted de inventário a partir de `main`, com evidência de CI do SHA exato e environment aprovado
- **THEN** o modo coleta informações sem mutação, sem executar ensaio temporário e sem receber caminho, alvo, fingerprint de aprovação ou recibo

### Requirement: Métricas de capacidade do host e PostgreSQL
O inventário SHALL registrar instante UTC, SHA e fingerprint; CPU/carga e memória; bytes/inodes disponíveis no Docker root; contagens agregadas de containers, volumes e redes; portas em uso; e saúde/versão do serviço `markina-gallery/db`.

#### Scenario: Inventário de host e PostgreSQL
- **WHEN** as fontes fixas de host, Docker e PostgreSQL retornam medições válidas
- **THEN** o resumo lista estados de container, portas publicadas e TCP/UDP sem IP/processo, além de health e `SHOW server_version` do PostgreSQL

### Requirement: Vinculação do inventário ao Docker local
Antes de consultar recursos Docker, o inventário SHALL validar sem expor o endpoint que `default` aponta para `unix:///var/run/docker.sock`. Cada consulta ao daemon SHALL fixar esse socket com `--host`; endpoints remotos MUST ser recusados.

#### Scenario: Contexto Docker remoto
- **WHEN** o endpoint configurado de `default` não é o socket local fixo
- **THEN** a operação falha com código sanitizado antes de consultar recursos Docker e não imprime endpoint, configuração ou credencial

### Requirement: Resumo de capacidade sanitizado e não aprovador
A saída SHALL incluir somente métricas allowlisted, sem nomes/IDs de recursos, caminhos, ambiente/configuração, logs, credenciais ou linhas de negócio. MUST distinguir coleta completa/parcial e manter avaliação `review_required`; nunca aprova suficiência automaticamente.

#### Scenario: Uma medição obrigatória está indisponível
- **WHEN** Docker, filesystem, portas ou PostgreSQL não fornecem uma medição válida
- **THEN** o inventário marca completude parcial ou retorna erro sanitizado, não transforma ausência em zero nem apresenta prontidão para ensaio
