# Proposal

## Why

O inventário protegido identifica as quatro imagens anteriores do piloto, mas a decisão sobre seu uso no ensaio requer evidência de origem e de inspeção das camadas pelos IDs exatos.

## What Changes

- Preparar uma auditoria manual protegida que processe as imagens da API, web, worker e proxy interno no host e devolva somente um relatório sanitizado.
- Identificar a origem declarada por revisão e digest e demonstrar a cobertura da configuração e de todas as camadas originais. Tratar padrões sensíveis como indícios para revisão.

## Capabilities

### New Capabilities

### Modified Capabilities

- `deployment-operations` — revisão somente leitura de imagens de referência do piloto.

## Impact

Reaproveita o inventário e o caminho SSH já usados pelo piloto. A execução depende da integração autorizada, do CI da main e da aprovação do ambiente protegido. Esta auditoria não exporta imagens nem autoriza promoção.
