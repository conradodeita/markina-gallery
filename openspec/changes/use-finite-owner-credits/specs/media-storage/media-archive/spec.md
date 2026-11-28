## ADDED Requirements

### Requirement: Recuperação fria da carteira finita do proprietário

Pedidos novos de recuperação fria do tenant do proprietário SHALL reservar e debitar créditos após restauração integral verificada, conforme o fluxo de tenants. Pedidos anteriores com `owner_exempt` SHALL preservar a isenção registrada; retry e replay MUST NOT converter um pedido histórico em cobrado. O prazo de novos pedidos do fotógrafo SHALL permanecer 30 dias após disponibilização.

#### Scenario: Novo pedido após conversão

- **WHEN** o proprietário solicita recuperar pasta de seu tenant com carteira finita
- **THEN** a taxa é mostrada, reservada e debitada somente após sucesso verificado

#### Scenario: Pedido anterior isento

- **WHEN** um pedido isento anterior é repetido ou reconciliado
- **THEN** permanece isento e não gera débito novo
