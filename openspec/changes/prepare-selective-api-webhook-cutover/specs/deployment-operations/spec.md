## ADDED Requirements

### Requirement: Migração reversível dos webhooks da API candidata
O publicador da API SHALL preservar a autenticação dos webhooks e o conjunto de eventos dos dois canais Evolution durante a troca de destino.

#### Scenario: Leitura posterior valida a troca
- **WHEN** ambos os canais correspondem ao destino e à configuração aprovados
- **THEN** o publicador SHALL migrar um canal por vez e confirmar cada destino por leitura posterior.

#### Scenario: Falha, resposta ambígua ou deriva
- **WHEN** uma tentativa de alteração falha ou a publicação não é confirmada
- **THEN** o publicador SHALL restaurar os canais alterados em ordem inversa, confirmar a reversão e recusar sobrescrever um estado externo divergente.

### Requirement: Composição reversível da troca da API
O publicador SHALL validar a candidata antes de migrar os webhooks e alterar o upstream público. A API original SHALL permanecer disponível para reversão.

#### Scenario: Falha após iniciar a troca pública
- **WHEN** uma verificação final ou o recarregamento falha
- **THEN** o publicador SHALL restaurar o upstream anterior e os webhooks antes de declarar a restauração verificada.

### Requirement: Separação da configuração operacional do proxy candidato
A configuração do proxy candidato SHALL ser preparada em um bundle versionado fora do checkout e SHALL manter o proxy original disponível durante a verificação e a reversão.

#### Scenario: Alteração limitada ao roteamento aprovado
- **WHEN** os arquivos de origem e seus hashes correspondem ao inventário
- **THEN** o bundle SHALL preservar as configurações comuns e alterar somente os upstreams da API e os roteamentos de domínio aprovados.

### Requirement: Candidatos sem exposição de tráfego na preparação
O publicador SHALL modelar a API e o proxy candidatos com aliases exclusivos, sem publicar portas nem substituir os serviços ativos antes da aprovação de corte.

#### Scenario: Configuração da API e do proxy preservada
- **WHEN** o runtime observado corresponde ao inventário aprovado
- **THEN** a API candidata SHALL preservar os mounts e as configurações fora das URLs de webhook conhecidas e o proxy SHALL montar somente o bundle versionado de leitura.

### Requirement: Persistência do destino Markina no edge
A troca do destino do host Markina SHALL usar o contrato de atualização do Nginx Proxy Manager e SHALL preservar seus demais campos de configuração.

#### Scenario: Alteração de host aprovada
- **WHEN** a identidade do host 3 e o destino original correspondem à revisão preparada
- **THEN** o publicador SHALL atualizar somente forward_host e conferir o host por leitura posterior.

#### Scenario: Recibo de preparação conferido antes do corte
- **WHEN** o publicador retoma uma preparação já executada
- **THEN** SHALL conferir sob lock o fingerprint, o bundle, os IDs originais e os IDs saudáveis dos dois candidatos registrados no journal. Uma preparação incompleta ou um journal com eventos posteriores SHALL impedir a retomada pelo caminho de primeira publicação.
