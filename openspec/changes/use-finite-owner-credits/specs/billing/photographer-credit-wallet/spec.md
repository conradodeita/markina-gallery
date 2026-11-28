## ADDED Requirements

### Requirement: Carteira finita do tenant do proprietário

O tenant associado de forma inequívoca ao `PlatformOwner` SHALL usar carteira finita após conversão autorizada. Novos uploads SHALL reservar e consumir créditos conforme o contrato de um tenant fotógrafo. O proprietário SHALL conceder créditos manualmente à própria carteira pelo fluxo global existente, com auditoria e idempotência, e MUST NOT iniciar checkout de pagamento para si mesmo.

#### Scenario: Proprietário utiliza o produto como fotógrafo

- **WHEN** a carteira finita do proprietário tem saldo e ele envia nova foto
- **THEN** a operação reserva e consome o crédito como no tenant fotógrafo
- **AND** a UI mostra saldo numérico e histórico, sem o rótulo “Ilimitado”

#### Scenario: Saldo insuficiente

- **WHEN** não há saldo disponível para nova foto
- **THEN** o upload é recusado antes do efeito e a UI oferece o caminho de concessão manual ao proprietário, sem checkout PIX/cartão próprio

#### Scenario: Proprietário administra outros fotógrafos

- **WHEN** o saldo do tenant próprio está zerado e o proprietário abre a Plataforma ou administra uma carteira de outro tenant
- **THEN** suas capacidades globais continuam disponíveis e não usam nem consomem o saldo do tenant próprio

### Requirement: Independência das capacidades globais do proprietário

O papel `PlatformOwner`, a Plataforma e a gestão dos demais tenants SHALL permanecer inalterados. Nenhuma ação administrativa global SHALL consultar, reservar ou consumir créditos da carteira do tenant próprio. Falta de saldo nessa carteira MUST NOT bloquear a administração global.

#### Scenario: Carteira própria sem saldo

- **WHEN** o proprietário tem saldo zero em seu tenant e administra outro fotógrafo
- **THEN** a ação global mantém os mesmos fatores, autorização, efeitos e auditoria anteriores
- **AND** a carteira do proprietário permanece inalterada

#### Scenario: Histórico anterior

- **WHEN** uma operação foi iniciada antes da conversão
- **THEN** replay, reconciliação e auditoria preservam o contrato capturado, sem débito retroativo
