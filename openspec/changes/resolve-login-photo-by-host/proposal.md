## Why

A foto já salva aparecia na prévia administrativa e em contextos de marca autenticados, mas a entrada direta usava arte padrão. A tela de login do endereço configurado precisa exibir a foto antes da sessão.

## What Changes

- Resolver somente a foto da entrada anônima pelo endereço reconhecido do tenant.
- Reusar o vínculo legado da origem pública quando existe uma única conta ativa sem endereço canônico próprio.
- Preservar a resolução por sessão ou convite, a arte padrão onde o endereço não identifica uma conta e o layout de smartphone.

## Capabilities

### Modified Capabilities

- `admin-branding/login-copy`

## Impact

Leitura dos dois endpoints de marca e cobertura de isolamento. A mudança reutiliza a coluna e o arquivo que já existem. O fluxo de gravação, o frontend e a infraestrutura ficam fora do escopo.
