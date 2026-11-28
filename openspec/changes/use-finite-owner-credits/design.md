## Context

Hoje a carteira do tenant do proprietário é `unmetered`; o snapshot mostra “Ilimitado”, o upload não consome créditos e a recuperação fria grava `owner_exempt`. O grant manual recusa carteiras ilimitadas. O estado real do servidor e operações em andamento ainda não foram inventariados nesta change.

## Decisions

- Identificar o tenant do proprietário exclusivamente pelo singleton `PlatformOwner` e seu membership ativo único; ausência ou ambiguidade falha fechado. Nunca selecionar por e-mail ou primeira linha.
- Não alterar `PlatformOwner`, suas permissões ou rotas globais. A mesma sessão preserva a separação entre contexto de fotógrafo do tenant próprio e ações globais do proprietário; a mudança de modo da carteira não concede nem revoga capacidades administrativas.
- Novas operações após a conversão usam carteira finita e o mesmo ledger dos tenants. O checkout de pagamento do próprio proprietário permanece desabilitado; créditos entram somente por concessão manual autenticada, idempotente e auditada.
- Não cobrar retroativamente uploads ou recuperações anteriores. Pedidos aceitos antes da conversão preservam `owner_exempt`, preço e prazo capturados; replay e retry respeitam o snapshot original.
- Preflight da conversão exige inventário de saldo/ledger, pedidos de arquivo frio, reservas, uploads em andamento e estados `unknown`/reconciliação. Se houver operação que possa atravessar a transição sem contrato comprovado, recusar a conversão até conciliar. Não criar saldo inicial implícito: saldo finito começa pelo ledger existente e concessão manual explícita.
- A promoção de modo em produção é ação separada, condicionada a backup validado, plano de impacto, rollback e autorização do proprietário. Desenvolvimento e teste usam dados sintéticos isolados.

## Open Questions

- Confirmar em inventário somente leitura se o tenant real do proprietário tem movimentos de ledger ou operações em aberto que exijam tratamento adicional antes da conversão.
- Confirmar que a regra de checkout próprio pode ser aplicada sem bloquear compras legítimas de outros tenants nem replays financeiros históricos.
