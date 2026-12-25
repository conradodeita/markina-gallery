## Why

A API candidata à recuperação seletiva precisa receber os dois callbacks do Evolution depois da transição. Manter o destino anterior após a retirada da API antiga interromperia os webhooks.

## What Changes

- Preparar a operação reversível dos bindings LEGACY_A e PILOT_B com preservação de eventos e autenticação.
- Validar as duas leituras iniciais, o resultado de cada escrita e a reversão caso a publicação não seja confirmada.

## Impact

- Affects specs: deployment-operations.
- Affects code: componente de transição interna a ser chamado pelo publicador protegido.
