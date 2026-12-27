## Why

O cadastro público conclui a criação da conta, mas o botão Entrar no painel aponta para /admin no domínio raiz, que retorna HTTP 404. O tenant recém-criado também não tem endereço reservado.

## What Changes

- Conectar a sessão do cadastro à escolha de endereço no próprio portal.
- Reutilizar a reserva de subdomínio e a liberação individual pelo Console do Proprietário.
- Mostrar o estado da reserva e direcionar ao painel somente quando o endereço estiver pronto.
- Retomar a mesma conta de teste, sem novo provisionamento.

## Capabilities

### Modified Capabilities

- `photographer-onboarding`: primeiro acesso com reserva e liberação do hostname.

## Impact

Portal público, API de cadastro e reserva, Console do Proprietário e validação do ingresso. Sem alteração do controle global de cadastro ou migração prevista.
