## ADDED Requirements

### Requirement: Carteira finita do tenant do proprietário

O tenant associado de forma inequívoca ao `PlatformOwner` SHALL usar carteira finita após conversão autorizada. Novos uploads SHALL reservar e consumir créditos conforme o mesmo contrato de um tenant fotógrafo. O proprietário SHALL conceder créditos manualmente à própria carteira pelo fluxo global existente, com auditoria e idempotência, e MUST NOT iniciar checkout de pagamento para si mesmo.

O papel global `PlatformOwner`, as capacidades de administração da Plataforma e a gestão de carteiras e operações dos demais tenants SHALL permanecer inalterados. O saldo finito do tenant próprio MUST NOT limitar ações administrativas globais.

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

#### Scenario: Histórico anterior

- **WHEN** uma operação foi iniciada antes da conversão
- **THEN** replay, reconciliação e auditoria preservam o contrato capturado, sem débito retroativo
