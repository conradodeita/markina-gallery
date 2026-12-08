## Why

O worker de ajuste foi publicado com a imagem genérica do worker de backup. O executável RawTherapee está ausente. As falhas do ajuste mantêm as fontes temporárias e bloquearam novos recebimentos quando a quota existente atingiu 64 fotos.

## What Changes

- Preparar a imagem ARM64 da revisão aprovada pelo Dockerfile exclusivo do ajuste, com prova de renderização pelo RawTherapee 5.13.
- Preparar a publicação isolada do consumidor de ajustes e a retomada da pasta afetada pelo fluxo administrativo existente. A publicação e a reexecução em produção requerem aprovação própria.

## Capabilities

### Modified Capabilities

- `deployment-operations` — recuperação restrita do worker de ajuste de prévias no schema `20261207_0135`.

## Impact

Worker sem portas externas, usando a rede interna e o volume de derivados existentes. A API, o indexador, o worker geral e o Nginx continuam ativos. A fila de ajustes e o lifecycle existente liberam as vagas após processamento durável. Os limites de retenção, fontes e créditos seguem seus contratos vigentes.
