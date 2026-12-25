## Context

A autorização atual cobre inventário e preservação do runtime. O candidato foi importado pelo canal privado. O checkout anterior permaneceu intacto.

## Decisions

- O workflow SHALL exigir execução manual na main, CI do suporte e CI do produto no SHA exato, além do ambiente protegido production.
- O coletor SHALL usar apenas inspeção do Docker e GET nas rotas públicas predefinidas. O coletor não inicia contêineres nem invoca SQL.
- O fingerprint SHALL incluir uma representação determinística dos IDs, configuração, redes, mounts e imagens candidatas. Os valores privados permanecem no host.
- O recibo identifica o estado observado para revisão. A troca de tráfego exige fluxo e autorização próprios.
