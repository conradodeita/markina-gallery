# Proposal

## Why

Em 04/12/2026, o diagnóstico READ ONLY no código B1 publicado mediu 14.730,42 ms na coleta fria de armazenamento, 2,04 ms em cache e 4,52 ms no COUNT de 8.415 fotos. A Visão Geral espera o JSON que inclui essa coleta. O proprietário pediu carregar o painel enquanto o card é calculado e continuar a integração em curso.

## What Changes

- Separar o carregamento do card de armazenamento do resumo operacional e da carteira.
- Mostrar estado de cálculo no card, total concluído ou indisponibilidade própria; não interpolar contador/progresso.
- Reutilizar medição e cache tenant-scoped existentes, sem polling, fila, scheduler ou mudança do prazo de frescor.
- Preservar por padrão o contrato completo antigo do resumo; oferecer projeção rápida explícita para a nova UI.

## Capabilities

### Modified Capabilities
- `gallery-sales/operational-gallery-interface`: carregamento independente da medição de armazenamento na Visão Geral.

## Impact

Frontend da Visão Geral, API administrativa e contratos sintéticos. Sem migration, credencial ou mutação de acervo. Integra a candidata Stitch/Aparência/B1, mas não altera os gates de sua publicação.
