## Context

O dialog modal dentro de details fechado tem dimensão zero e torna o restante do documento inerte.

## Decisions

Transferir o dialog para document.body via portal React. Preservar a propriedade do componente, o ciclo de vida e os callbacks.
