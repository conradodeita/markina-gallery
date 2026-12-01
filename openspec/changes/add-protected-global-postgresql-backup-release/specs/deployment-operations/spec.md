# Spec Delta

## ADDED Requirements

### Requirement: Release do backup PostgreSQL é separado do release API/web
A publicação do backup PostgreSQL global SHALL usar fluxo protegido e allowlist próprios, separado do release API/web. O fluxo API/web vigente SHALL continuar a recusar migrations, alterações de Docker/Compose e workers; caminhos genéricos não podem ampliar nenhum dos dois escopos.

#### Scenario: Candidato global de backup
- **WHEN** o candidato inclui as migrations ou o target de worker do backup global
- **THEN** o release API/web o recusa e somente o fluxo protegido específico pode avaliar sua publicação

### Requirement: Código e artefatos de release pertencem ao mesmo SHA
O fluxo específico SHALL exigir SHA completo alcançável em `main`, CI verde para esse SHA, diff dentro da allowlist exata e bundles imutáveis vinculados ao mesmo run; inventário e aprovação SHALL ser vinculados ao SHA e fingerprint correspondentes.

#### Scenario: SHA, CI, diff ou bundle diverge
- **WHEN** qualquer evidência, path, bundle ou inventário pertence a outro SHA/run ou excede a allowlist
- **THEN** o fluxo falha fechado antes de alterar o schema ou iniciar serviços

#### Scenario: Manifesto transportado entre jobs
- **WHEN** o criador grava o manifesto e o job seguinte verifica o artifact
- **THEN** o SHA-256 dos bytes canônicos gravados SHALL ser idêntico ao digest verificado, sem newline/BOM acrescentado pelo criador

### Requirement: Migrations do backup são explícitas e ordenadas
O fluxo SHALL aplicar somente a cadeia aprovada `20261127_0127` → `20261128_0128` → `20261128_0129` → `20261130_0130` → `20261130_0131` → `20261130_0132`, com a imagem `migrate` do mesmo SHA, e confirmar a revisão `20261130_0132` antes de iniciar os binários compatíveis de `api`, `web` e `worker`.

#### Scenario: Migração compatível
- **WHEN** o preflight confirma a revisão inicial exata, backup validado e aprovação do inventário, e as seis migrations concluem na ordem
- **THEN** o fluxo verifica a revisão final antes de iniciar somente os serviços incluídos no bundle aprovado

#### Scenario: Revisão inicial, migration ou revisão final diverge
- **WHEN** o schema não corresponde ao ponto de partida, uma migration falha ou a revisão final não é `20261130_0132`
- **THEN** o fluxo interrompe a publicação, preserva dados e evidências e não inicia binários incompatíveis

### Requirement: Rollback de código preserva o schema expandido
Após aplicar a cadeia de migrations, rollback de aplicação SHALL preservar o schema expandido e os registros operacionais. O fluxo MUST NOT executar downgrade enquanto houver registros de operação/auditoria, e MUST NOT tratar restauração do banco ativo como rollback automático.

#### Scenario: Falha após migration
- **WHEN** a publicação de código falha depois que uma ou mais migrations foram aplicadas
- **THEN** o fluxo interrompe novas mutações, conserva o schema/dados e usa somente recuperação de código previamente aprovada e compatível

### Requirement: Publicação não ativa o backup sem seus gates próprios
A publicação SHALL manter a rotina global inativa até configuração de destino/custódia, capacidade e ensaio aprovados separadamente. Restore local sintético autorizado SHALL selecionar somente o snapshot mais recente validado, sem fallback; SHALL limpar imediatamente recursos e recibos temporários, preservando apenas o registro operacional mínimo e sanitizado.

#### Scenario: Gates de ativação ausentes
- **WHEN** destino, custódia, capacidade ou ensaio ainda não foram aprovados
- **THEN** nenhum backup, retenção, prune, upload remoto ou restore operacional é iniciado

#### Scenario: Restore sintético local
- **WHEN** um teste local de recuperação é autorizado e existe snapshot validado
- **THEN** usa somente o mais recente validado, não tenta snapshot anterior e remove recursos/recibos transitórios ao terminar, inclusive após falha

### Requirement: Imagens do bundle comprovam identidade antes do empacotamento
Cada imagem SHALL comprovar Image ID SHA-256, plataforma linux/arm64, revision igual ao SHA aprovado e target correspondente entre migrate, api, web e backup-worker antes de entrar no bundle. Tags não substituem essa prova.

#### Scenario: Imagem de outra revisão ou papel
- **WHEN** imagem, plataforma ou labels divergem, estão ausentes ou são ambíguos
- **THEN** a preparação SHALL falhar antes de salvar o bundle

### Requirement: Importação não substitui a prova de identidade do bundle
Antes de parar escritores ou aplicar schema, o executor SHALL verificar que cada imagem importada corresponde ao Image ID do bundle aprovado, plataforma linux/arm64 e labels do SHA e papel esperados. Um resultado textual de docker load ou tag não constitui essa prova. A verificação SHALL ocorrer sob o lock operacional do executor e usar o recibo verificado do bundle, não IDs livres enviados pelo usuário.

#### Scenario: Imagem importada difere da imagem aprovada
- **WHEN** qualquer um dos quatro targets está ausente, duplicado, tem Image ID diferente ou metadados incompatíveis
- **THEN** a verificação SHALL recusar a sequência antes de parar escritores, aplicar migrations ou publicar serviços, sem remover imagens para compensar
