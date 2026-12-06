# Proposal

## Why

Em produção (`d59ad966`), a Visão geral apresenta “Sem capa” de forma incondicional: o resumo não projeta a capa e o card não renderiza fotografia. O proprietário solicitou que as capas apareçam com carregamento rápido.

## What Changes

- Informar a capa autorizada nos até cinco atalhos de galerias recentes, usando a resolução vigente de capa e de arquivo frio.
- Preferir a miniatura local já gerada, com contingência para a prévia administrativa existente quando a miniatura não estiver disponível; nunca servir original nem processar imagens no ciclo HTTP.
- Exibir capa integral, carregamento independente, ausência e falha por card, preservando métricas, carteira, estado e links.

## Capabilities

### Modified Capabilities

- `gallery-sales/operational-gallery-interface`: capas reais nos atalhos da Visão geral, com estados e carregamento independente.
- `media-storage/protected-previews`: seleção opcional da miniatura administrativa com autorização, contingência e privacidade preservadas.

## Impact

Resumo administrativo, rota existente de prévia administrativa e cards de `/admin`, sem dependências novas, migration, alteração de carteira ou jobs. A base isolada é a revisão confirmada das imagens web/API de produção; o checkout do servidor está em outra revisão e não é tomado como prova da publicação. Preservar o checkout raiz e as worktrees existentes. A carteira finita e o vínculo do restore ao snapshot seguem no chat de origem: integrar somente por decisão explícita, com revisão dos mesmos arquivos compartilhados. Merge, deploy, servidor e dados reais ficam fora da implementação local autorizada.

A manutenção limita-se a substituir o placeholder fixo e reutilizar resolvedores, variantes e headers existentes; não há exclusão ou refatoração geral planejada.
