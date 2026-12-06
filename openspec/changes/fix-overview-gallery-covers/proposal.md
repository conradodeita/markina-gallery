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
- `deployment-operations`: empacotamento isolado, publicação protegida sem migration e preservação do hotfix na publicação posterior da carteira.

## Impact

Resumo administrativo, rota existente de prévia administrativa e cards de `/admin`, sem dependências novas, migration, alteração de carteira ou jobs. A base isolada é a revisão confirmada das imagens web/API de produção; o checkout do servidor está em outra revisão e não é tomado como prova da publicação. Preservar o checkout raiz e as worktrees existentes. A carteira finita e o vínculo do restore ao snapshot seguem no chat de origem: integrar somente por decisão explícita, com revisão dos mesmos arquivos compartilhados. Merge, deploy, servidor e dados reais ficam fora da implementação local autorizada.

A manutenção limita-se a substituir o placeholder fixo e reutilizar resolvedores, variantes e headers existentes; não há exclusão ou refatoração geral planejada.

## Publicação isolada autorizada

Após integração do PR #514, o proprietário solicitou publicar somente as capas antes da carteira. O empacotamento usa o commit isolado `8a65f1a1` sobre produção `d59ad966`, sem as mudanças da carteira existentes na main. Reutiliza o formato imutável API/web e a base publicada, em runner ARM64, sem acesso ao host ou segredos operacionais. A troca protegida 0134 exige perfil e fingerprint próprios; gates 0126/0133 não serão enfraquecidos. O chat da carteira confirmou bloqueio do pacote antigo `41844a14` e reconstrução após recibo de publicação do hotfix.
