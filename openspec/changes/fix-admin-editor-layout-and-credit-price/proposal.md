# Proposal

## Why

O proprietário relatou deslocamento da orientação de Organização na etapa 04 e do botão Vincular com nomes longos na etapa 05, pediu preço dos pacotes em moeda com vírgula e forneceu novo texto para a configuração do WhatsApp.

## What Changes

- Manter orientação e controles da Organização dentro do painel responsivo da etapa 04.
- Permitir quebra do nome longo sem comprimir/desalinhar Vincular e Editar na etapa 05.
- Mostrar/editar o preço opcional dos pacotes em unidade monetária decimal (`1,00`, `2,00`, `10,50`), convertendo para centavos inteiros somente na API; preservar valor vazio e validações existentes.
- Substituir a orientação WhatsApp exatamente pelo texto fornecido, sem mudar pareamento, sessão ou tratamento de segredos.

## Capabilities

### Modified Capabilities

- `gallery-sales/operational-gallery-interface`: legibilidade e alinhamento responsivo das etapas 04/05.
- `billing/photographer-credit-wallet`: entrada/apresentação decimal do preço do pacote com contrato monetário da API preservado.

## Impact

Somente frontend: CSS do editor, formulário e testes focados de pacotes, texto do WhatsApp. Sem backend, migration, credenciais, mudança financeira ou deploy. Base conferida `f5697b30eae99f4cabf449f5609de8b75ac33eac`; labels das imagens API/web publicadas identificam `c20d1b32`, ambas saudáveis. Checkout raiz e trabalhos anteriores preservados. Reutilizar parser/formatação monetária existente; manutenção limitada às classes/estado diretamente afetados. Validação proporcional solicitada: conferência visual sintética desktop/celular, contratos focados de preço, lint/typecheck/build aplicáveis, sem suítes backend ou ensaio operacional.
