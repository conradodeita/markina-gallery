## ADDED Requirements

### Requirement: Pasta mais recente primeiro na galeria da cliente

A galeria SHALL ordenar por criação decrescente as pastas com fotos disponíveis para a cliente. No modo individual a primeira pasta SHALL abrir automaticamente ao entrar.

#### Scenario: Fotos disponíveis em duas pastas criadas em datas diferentes

- **WHEN** a cliente abre a galeria com fotos disponíveis em uma pasta nova e em uma antiga
- **THEN** a pasta nova aparece primeiro e abre inicialmente no modo individual
- **AND** a pasta antiga permanece acessível pela navegação.
