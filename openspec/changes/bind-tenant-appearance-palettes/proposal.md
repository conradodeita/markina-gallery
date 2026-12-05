# Proposal

## Why

Os controles atuais permitem que cada navegador escolha o acabamento e o modo independentemente, então clientes de um mesmo fotógrafo podem ver identidades visuais diferentes. O fotógrafo precisa escolher a identidade de sua marca; cada cliente deve poder alternar somente claro/escuro dentro dessa paleta.

## What Changes

- Substituir o dropdown atual de Aparência por um modal responsivo com dez famílias de cores inspiradas nas referências fornecidas: Neutros, Rubi, Verde, Terra, Azul, Rosa, Sol, Oceano, Violeta e Âmbar.
- Persistir a paleta no tenant do fotógrafo e aplicá-la ao painel e às galerias públicas daquele tenant.
- Permitir ao fotógrafo selecionar a paleta; permitir ao cliente somente alternar Claro/Escuro da paleta do fotógrafo.
- Preservar legibilidade forte em todo o texto e controles da interface, incluindo texto secundário, desabilitado, estados, diálogos e texto sobre fotografias, em todas as paletas e modos; não usar somente a cor para comunicar estado.
- Usar pares de tokens verificados para cada paleta e modo, com contraste mínimo WCAG AA: 4.5:1 para texto normal e 3:1 para texto grande e componentes/indicadores essenciais.
- Manter fotografias, logos, favicons e QR Codes sem filtros ou alterações de cor.

## Capabilities

### New Capabilities

- `tenant-appearance`: paleta de marca e preferência de modo por galeria/tenant.

### Modified Capabilities

- `tenant-foundation`: identidade tenant-scoped inclui o identificador público allowlisted da paleta, sem expor outras configurações do tenant.

## Impact

Frontend de aparência, painel autenticado, shells de galerias públicas, persistência tenant-scoped e contratos de leitura pública. Poderá exigir migration aditiva se não houver coluna/registro de configuração tenant-scoped compatível. Sem mudança em fotografia, cobrança ou credenciais.
