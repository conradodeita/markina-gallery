## Why

Aviso contextual de recusa.

## What Changes

O sistema SHALL revalidar a sessão após recusa. Um 403 de leitura isolado, com sessão ainda válida, SHALL ficar com a superfície que fez a requisição.

## Capabilities

### Modified Capabilities

- `auth`

## Impact

Revalidar leituras e mutações, reservando aviso global de operação para mutações recusadas e o de área para recusa contextual confirmada. Preservar a deduplicação.
