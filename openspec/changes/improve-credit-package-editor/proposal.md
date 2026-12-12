# Proposal

## Why

O proprietário solicitou uma grade para escolher os ícones dos benefícios pelos desenhos e pediu opções para grupos, pagamentos, galerias privadas, escolas, corridas, formaturas, busca facial e WhatsApp. O seletor atual mostra os nomes numa lista nativa e exibe apenas o desenho já escolhido.

Em produção, cinco requisições de criação retornaram HTTP 422. Em teste sintético, o formulário produziu uma combinação de preço preenchido com moeda vazia que a API recusa. O formulário precisa orientar o proprietário antes da confirmação.

## What Changes

- Oferecer a biblioteca ampliada como uma grade visual em cada benefício, com opção padrão, seleção perceptível e rótulos acessíveis.
- Aceitar os novos identificadores no contrato existente de criação, edição e leitura dos pacotes.
- Validar no formulário a configuração comercial exigida pela API e mostrar mensagens para os campos que precisam de correção.

## Capabilities

### Modified Capabilities

- `platform-admin/owner-console` recebe a grade de ícones e a validação local para criar ou editar pacotes.

## Impact

A grade substitui o seletor de texto existente. O catálogo continua desenhando os ícones a partir da mesma biblioteca. A configuração comercial continua dependendo da autoria, da reautenticação e da validação do servidor. As mudanças afetam apenas frontend e API. Os novos identificadores são armazenados no JSON já disponível no schema 0137.
