# Proposal

## Why
O fotógrafo precisa convidar individualmente clientes que selecionaram fotos e não finalizaram, usando mensagem própria e os canais existentes.

## What Changes
- Card Lembrete de seleção em aberto em Notificações, por Tenant, com push e WhatsApp independentes e variáveis numero_fotos e url_carrinho.
- Ação individual em Vendas e pagamentos, confirmação com destinatário, quantidade e textos/canais disponíveis; nenhuma rotina automática ou envio em massa.
- Snapshot e idempotência por intenção, revalidação na confirmação e no worker, auditoria e resultado por canal.

## Capabilities
### New Capabilities
Nenhuma.
### Modified Capabilities
- messaging: lembrete manual para seleção em aberto, isolado por Tenant e cliente.

## Impact
Frontend, API e consumidores de notificações existentes, sem migration, novo transporte, credencial, ativação de flags ou deploy. A frase sobre remoção é somente texto editável, sem exclusão/agendamento de fotos.
