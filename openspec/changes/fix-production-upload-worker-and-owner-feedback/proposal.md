## Why

O upload real de 413 JPEGs para a pasta do proprietário parou após 64 fontes aceitas e 65 ativos criados. O worker geral encerrou por deadlock PostgreSQL às 14:15:17 de 30/11/2026, com restart policy `no`; sem derivados consumidos, a API aplica backpressure HTTP 503. A interface também repete a condição ilimitada por arquivo.

## What Changes

- Recuperar somente o worker geral existente e configurar reinício após falha, com rollback da configuração anterior.
- Corrigir os ciclos de locks observados entre o gate de upload da API e as referências de mídia dos workers, usando o modo NO KEY UPDATE já previsto no gate sem dispensar a autorização de conta.
- Mostrar uma única indicação de carteira ilimitada no envio, preservando confirmação financeira pelo servidor e tratamento de pendências.
- Preservar código/imagens anteriores, registrar evidências e validar o lote completo, sem duplicação, migration ou integração ao SaaS.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `deployment-operations`: recuperação individual do consumidor de derivados após falha transitória.
- `billing/photographer-credit-wallet`: feedback não repetitivo da carteira ilimitada durante upload.
- `media-storage/protected-previews`: geração concorrente de derivados com recebimento de fotos, preservando idempotência e recuperação transacional.

## Impact

Worker geral, componente web de feedback de upload e gates de admissão do upload da API. Schema, regras de carteira, dependências, modelos e serviços de terceiros preservados. Hotfix autorizado expressamente pelo proprietário no documento do pedido; worktree exclusiva baseada no commit rotulado da API implantada `bfe511f850224823254b0fc9f51fa7ff60ecfba0`. A origem exata da web e os bytes de cada componente serão verificados antes de sua publicação.
