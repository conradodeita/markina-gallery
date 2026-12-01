## Why

O proprietário quer experimentar a mesma carteira, consumo por upload e recuperação fria usados por fotógrafos tenants. A isenção `unmetered` atual oculta esses custos no tenant do proprietário. O servidor já contém dados reais; a conversão exige preservar histórico e impedir débitos retroativos.

## What Changes

- O tenant autenticado do `PlatformOwner` passa a usar carteira `finite`, com saldo concedido manualmente pelo controle global existente.
- Uploads novos e novos pedidos de recuperação fria usam os mesmos contratos de reserva, consumo, preço e reconciliação dos demais tenants.
- O proprietário continua com poderes administrativos globais, mas seu próprio tenant não usa checkout PIX/cartão para adquirir créditos; a concessão manual é auditada.
- A mudança afeta somente o comportamento comercial da carteira do tenant próprio quando o proprietário atua como fotógrafo. Seu papel `PlatformOwner`, a página Plataforma e as capacidades de administração dos demais tenants permanecem intactos.
- Operações e recibos anteriores preservam o modo e a isenção contratados. A mudança de modo ocorre somente após preflight autoritativo, sem mexer em dados reais durante o desenvolvimento local.

## Impact

Afeta `tenant_credit_wallet`, concessões, upload, arquivo frio, Console/Créditos e fixtures. Requer migration/procedimento aditivo e reversível por operação aprovada, testes sintéticos, revisão de compatibilidade e autorização operacional específica para a base real. Não altera cobrança de outros tenants nem habilita cadastro público.
