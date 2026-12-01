## Why

O filtro financeiro mistura visualmente estados de pagamentos de origens diferentes e não permite consultar diretamente clientes com seleção sem pedido. O proprietário autorizou em 01/12/2026 corrigir e publicar este hotfix isolado do desenvolvimento SaaS, após aprovar o escopo descrito na conversa.

## What Changes

- Acrescentar “Seleções em aberto” à situação financeira.
- Distinguir PIX do sistema, Mercado Pago — PIX e Mercado Pago — cartão de crédito no filtro de provedor e meio.
- Aplicar os mesmos critérios à listagem e ao CSV, mantendo filtros de cliente, galeria e período.
- Publicar somente API/web sobre seus runtimes atuais, preservando hotfixes anteriores e desenvolvimento local.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `gallery-sales/payment-operations-dashboard`: consulta explícita de seleções abertas e origem/meio de pagamento.

## Impact

Página administrativa de pagamentos, parâmetros opcionais da API/listagem/CSV e testes sintéticos. Sem migration, alteração financeira, checkout, credenciais, workers ou dependências. Trabalho na branch `codex/hotfix-sales-financial-filters-20261201`, base `e93c1bb4`, sem copiar modificações das worktrees de desenvolvimento.
