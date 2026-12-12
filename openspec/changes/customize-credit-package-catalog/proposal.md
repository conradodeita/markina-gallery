# Proposal

## Why

Os fotógrafos precisam comparar os pacotes de crédito em cartões que mantenham o acabamento do protótipo e acompanhem a paleta escolhida para o painel. O proprietário já pode editar nome e descrição e quer adaptar também os demais textos comerciais de cada oferta.

## What Changes

- Na área Créditos do fotógrafo, exibir os pacotes ativos em uma grade responsiva com superfície translúcida, degradê, preço em destaque, faixa de quantidade de créditos com ícone e ações alinhadas. Cada benefício exibe um ícone ao lado do texto, usando as cores da paleta. Aplicar a paleta vigente do tenant aos cartões e ao diálogo de compra, respeitando o modo Claro/Escuro. A grade se adapta a celular, tablet e desktop, com degradê legível mesmo quando o navegador não renderiza o desfoque.
- No Console do Proprietário, ampliar o cadastro de cada pacote com lista opcional de benefícios, escolha de ícone por benefício em um seletor com prévia, texto opcional de selo de destaque e rótulo opcional para o botão de compra. Reutilizar os campos existentes de nome e descrição. Preencher o selo aplica o destaque visual ao pacote.
- Ao selecionar um pacote, apresentar o resumo da compra e o checkout transparente Mercado Pago no diálogo visual da referência. O resumo usa nome, quantidade e valor confirmados na preparação pelo servidor.
- Manter a oferta global para os fotógrafos elegíveis. A paleta individual de cada tenant dá cor à mesma oferta configurada pelo proprietário.

## Capabilities

### Modified Capabilities

- `billing/photographer-credit-wallet`: renderização do catálogo e do conteúdo comercial configurado na área Créditos do fotógrafo.
- `platform-admin/owner-console`: edição e persistência dos textos comerciais e dos ícones de benefícios por pacote pelo proprietário.
- `billing/mercadopago-credit-purchases`: resumo autorizado e apresentação do checkout no diálogo temático.

## Impact

A mudança afeta `/admin/credits`, o cadastro global de pacotes, a leitura autenticada do catálogo e a apresentação do checkout. Prevê uma migration aditiva para os campos opcionais de apresentação de pacotes existentes e novos. As regras de carteira, preço, quantidade de créditos, meios de pagamento e elegibilidade seguem os contratos vigentes.

## Non-goals

- Importar os pacotes, valores, benefícios, parcelamentos ou o pagamento simulado do protótipo.
- Criar assinaturas, personalização de HTML/CSS, regras de ofertas por tenant ou outro checkout.
- Executar migration em base remota ou publicar durante a revisão da proposta.
