# Spec Delta

## ADDED Requirements

### Requirement: Publicação protegida do catálogo de créditos no schema 0137

A publicação SHALL exigir inventário atualizado, SHA com CI aprovada, candidatos comprovados, recibo de backup válido e autorização específica. A expansão SHALL aplicar somente 0136 → 0137, em transação delimitada. A operação com os demais serviços ativos SHALL depender de compatibilidade sintética comprovada e aprovação explícita da exceção.

#### Scenario: Expansão aprovada

- **WHEN** todas as evidências e autorizações correspondem ao manifesto
- **THEN** o publicador aplica a expansão, troca API e web, preserva os demais serviços e registra a saúde final

#### Scenario: Contenção ou inventário divergente

- **WHEN** a expansão excede seus limites ou o inventário diverge
- **THEN** o publicador recusa a troca dos serviços e registra o ponto de parada

#### Scenario: Recuperação autorizada depois da expansão

- **WHEN** o schema já foi expandido e a recuperação do par anterior compatível foi autorizada
- **THEN** o executor preserva a revisão 0137 e os dados de catálogo durante a recuperação
