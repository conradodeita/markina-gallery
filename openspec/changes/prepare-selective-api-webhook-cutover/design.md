## Context

A leitura de produção confirmou os dois canais habilitados, as mesmas opções dos ensaios sintéticos e o destino interno api. O Evolution retorna webhookByEvents e webhookBase64 na leitura e recebe byEvents e base64 na gravação.

## Decisions

O componente SHALL tratar somente LEGACY_A e PILOT_B. O destino SHALL passar do alias api ao alias interno api-31b8396d na mesma porta e rota. O componente recebe o transporte autenticado, a verificação do guard e o journal do publicador. Ele SHALL registrar intenção antes de escrever, preservar headers e eventos e exigir leitura posterior. O journal não recebe headers nem credenciais.

A API antiga SHALL permanecer acessível enquanto o publicador revisa a confirmação final. Uma falha depois de uma tentativa de escrita SHALL iniciar a reversão em ordem inversa. O componente só poderá reescrever um canal quando o estado observado corresponder ao original ou ao estado esperado da transição. Se houver divergência externa, o publicador SHALL preservar as duas APIs e pedir recuperação supervisionada.

Este componente não dispõe de entrada executável de produção. O fluxo final ainda exige transporte e journal operacionais, validação da candidata, troca pública, aprovação separada e ensaio da composição.
