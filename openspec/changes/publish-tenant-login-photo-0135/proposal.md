## Why

Publicar os três ajustes do PR #520. O modelo da API espera uma coluna nova de marca. Os canais de web e de migração históricos não admitem esta janela.

## What Changes

Preparar um fluxo isolado para a expansão de 0134 a 0135 e a troca de API e web, com inventário e aprovação protegidos.

## Capabilities

### Modified Capabilities

- `deployment-operations`

## Impact

Oracle Markina, domínio markina.pickyourpic.com.br e proxy em 127.0.0.1:8080. Uma coluna opcional e somente os contêineres da API e web entram no plano de alteração.
