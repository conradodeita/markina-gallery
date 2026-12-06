# Proposal

## Why

O proprietário quer consultar o consumo equivalente do acervo já enviado e começar a testar novos uploads com saldo zero. A concessão manual continua sendo uma ação deliberada de quem administra a plataforma.

## What Changes

- Exibir no histórico da carteira própria o consumo informativo das fotos anteriores à conversão, separado das movimentações que compõem o saldo.
- Abrir a carteira finita do proprietário com saldo disponível exibido como `0,00`. Qualquer crédito utilizável vem de concessão explícita após a conversão.
- Restringir a concessão manual ao proprietário da plataforma para sua carteira e para as carteiras finitas de outros fotógrafos.

## Capabilities

### Modified Capabilities

- `billing/photographer-credit-wallet` — consulta histórica, abertura com saldo zero e autoridade para concessão manual.
- `deployment-operations` — publicação de API e web mantendo 0134 e aprovação independente da conversão.

## Impact

Afeta o procedimento de conversão, o histórico e a apresentação do saldo em Créditos. Reutiliza a concessão auditada existente e a validação de identidade de `use-finite-owner-credits`. A regra de compra dos demais fotógrafos continua aplicável. A adoção em produção depende da revisão e da janela operacional da conversão.
