# Proposal

## Why

O acompanhamento somente leitura de 08/12/2026 confirmou buscas expiradas, uma busca por rosto indexado que demorou 21min30s e reinício do worker associado a deadlock seguido de lease inválido. O proprietário autorizou preparar e testar uma correção local, priorizando clique no rosto com vários clientes.

## What Changes

- Impedir que um erro secundário de lease durante o tratamento de erro de banco encerre o consumidor ou altere um claim já substituído/cancelado.
- Reproduzir conflitos de busca/retenção em PostgreSQL e corrigir somente a ordem de locks comprovadamente afetada.
- Reduzir consultas repetidas por rosto no caminho real de busca, preservando autorização, revogação, snapshot, fingerprint, exclusão e publicação somente de fotos permitidas.
- Cobrir clique por região com múltiplos clientes e galeria com milhares de fotos/rostos usando os guardas reais, além dos testes existentes de upload.

## Capabilities

### New Capabilities

Nenhuma capacidade de produto nova.

### Modified Capabilities

- `privacy-biometric/facial-production-runtime`: recuperação de erro transitório/lease e limites de trabalho por consulta. O contrato vigente está na change ativa `productionize-facial-search`, ainda sem consolidação correspondente em specs principais.
- `privacy-biometric/direct-region-search-experience`: execução isolada por cliente no clique em rosto, conforme a change ativa `simplify-mobile-gallery-face-search`.
- `deployment-operations`: publicação limitada de API/consumidores faciais sobre imagens inventariadas em 0135, com drenagem, journal e revisão protegida, conforme autorização posterior.

## Impact

Worker, fila durável, comparação do índice e testes sintéticos de backend. Nenhuma alteração de schema, thresholds, consentimento, retenção, limites de recursos, prioridade entre origens, contratos de rate limit/backpressure ou interface é autorizada. A autorização inicial era somente local; em 09/12/2026 o proprietário solicitou aproveitar a janela sem uso facial para avançar com a correção, autorizando a preparação de integração/publicação controlada. Preservar fotos reais, exceção do lote anterior e worker RawTherapee. A avaliação de código substituído fica limitada às consultas e handlers efetivamente alterados.
