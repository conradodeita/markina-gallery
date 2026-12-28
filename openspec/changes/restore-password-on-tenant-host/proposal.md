## Why

O login da conta de teste abriu o painel no subdomínio, mas o botão de recuperação fez um pedido que a API recusou com HTTP 404. O endereço de redefinição gerado pelo caminho central também leva à Markina. O fotógrafo precisa completar a recuperação no endereço da própria conta.

## What Changes

- Permitir a recuperação por e-mail em subdomínios canônicos já liberados, com origens verificadas e vínculo à conta daquele tenant.
- Gerar o link de redefinição no próprio subdomínio e verificar esse vínculo no resgate.
- Preservar a recuperação prévia de contas sem endereço liberado e a validade dos links legados.

- Disponibilizar Esqueci minha senha no modal de entrada do portal público. A pessoa pode informar só o e-mail verificado e receber o link no endereço de sua própria conta.
