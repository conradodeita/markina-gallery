## ADDED Requirements

### Requirement: Migração reversível dos webhooks da API candidata
O publicador da API SHALL preservar a autenticação dos webhooks e o conjunto de eventos dos dois canais Evolution durante a troca de destino.

#### Scenario: Leitura posterior valida a troca
- **WHEN** ambos os canais correspondem ao destino e à configuração aprovados
- **THEN** o publicador SHALL migrar um canal por vez e confirmar cada destino por leitura posterior.

#### Scenario: Falha, resposta ambígua ou deriva
- **WHEN** uma tentativa de alteração falha ou a publicação não é confirmada
- **THEN** o publicador SHALL restaurar os canais alterados em ordem inversa, confirmar a reversão e recusar sobrescrever um estado externo divergente.
