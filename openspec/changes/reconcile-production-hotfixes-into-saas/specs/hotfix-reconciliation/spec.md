## ADDED Requirements
### Requirement: Hotfixes publicados são preservados no candidato SaaS
O candidato SHALL preservar os contratos de upload e filtros financeiros descritos nas changes fix-production-upload-worker-and-owner-feedback e fix-production-sales-financial-filters, portando semanticamente os deltas para a main recente sem executar patchers antigos nem alterar produção.
#### Scenario: Upload concorrente e resumo parcial
- **WHEN** uploads concorrem com processamento e um arquivo ou fechamento falha
- **THEN** o candidato SHALL manter autorização/isolamento, ordem de locks aprovada e contagem somente de envios confirmados, sem esconder pendências nem reenviar fotos automaticamente
#### Scenario: Suspensão concorrente com geração
- **WHEN** suspensão e geração disputam o lock da mesma conta
- **THEN** as transações SHALL ser serializadas: suspensão já confirmada impede geração, enquanto a suspensão concorrente aguarda a transação de geração já admitida; novas gerações após suspensão confirmada SHALL ser recusadas e outra conta ativa SHALL continuar progredindo
#### Scenario: Consulta de seleções e meios de pagamento
- **WHEN** o operador filtra seleções abertas ou provedor/meio
- **THEN** o candidato SHALL preservar segregação de Tenant, seleções sem pedidos, limpeza do meio na UI e filtros equivalentes na listagem/CSV, sem alterar estados financeiros

### Requirement: Porte preserva a política finita do proprietário
O porte SHALL preservar reserva e consumo de créditos quando o proprietário opera em carteira finite, sem conceder isenção em função de seu papel. A integração da change use-finite-owner-credits MUST permanecer como dependência explícita da publicação comercial.
#### Scenario: Concessão própria e saldo esgotado
- **WHEN** o proprietário concede um crédito a si e envia uma foto em sua carteira finite
- **THEN** a concessão SHALL ser idempotente, a reserva e o débito SHALL consumir esse crédito e nova reserva sem saldo SHALL ser recusada, preservando sua autoridade de concessão a outros Tenants
