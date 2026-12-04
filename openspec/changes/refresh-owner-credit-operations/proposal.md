## Why

A operação global de créditos reúne catálogo comercial, carteiras de fotógrafos e revisões financeiras. A interface precisa tornar visíveis os limites de cada operação e acomodar formulários e comprovantes em telas pequenas.

## What Changes

- Organizar o catálogo global e o formulário de criação ou edição de pacotes.
- Organizar busca de carteiras, concessão, revogação, revisão financeira e histórico de recuperação de mídia do proprietário.
- Preservar a carteira e a compra de créditos do fotógrafo.
- Usar o shell Dourado Claro na rota compartilhada Créditos, com rótulos neutros até o ramo autorizado ser conhecido, sem expor controles globais à sessão do fotógrafo.

## Capabilities

### Modified Capabilities

- `platform-admin/owner-console`: apresentação dos controles globais de créditos.

## Impact

Somente a variante de proprietário na rota `/admin/credits`. As operações usam dados, autorização e endpoints existentes. Não são introduzidas alterações na contabilidade, cobrança ou recuperação de mídia.
