## ADDED Requirements

### Requirement: Feedback único de carteira ilimitada no upload

A interface SHALL apresentar uma única indicação de carteira ilimitada por painel de upload e MUST NOT repetir a mesma explicação para cada arquivo ilimitado. Confirmações autoritativas, indisponibilidade de consulta e pendências financeiras MUST permanecer distinguíveis e não interromper o progresso por repetição visual.

#### Scenario: Lote do proprietário

- **WHEN** vários arquivos retornam condição ilimitada confirmada pelo servidor
- **THEN** a interface mostra o resumo da carteira uma vez e não acumula mensagens ilimitadas por arquivo

#### Scenario: Consulta ou confirmação pendente

- **WHEN** existe erro ou estado financeiro não confirmado
- **THEN** a interface preserva o feedback de pendência sem inventar saldo ou dispensar autorização no backend
