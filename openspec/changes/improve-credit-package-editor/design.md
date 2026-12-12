# Design

## Context

A change `customize-credit-package-catalog` introduziu oito identificadores em `CreditPackageBenefitInput`. A apresentação React usa o mesmo símbolo no formulário e nos cartões. O cadastro de pacotes exige preço e moeda em conjunto, e um pacote ativo precisa dos dois campos. O teste anterior simulava sucesso do frontend mesmo ao receber preço sem moeda.

## Decisions

1. Usar controles de rádio nativos em uma grade expansível por benefício. Cada opção mostra seu desenho com o nome, com foco visível, indicação da opção escolhida e largura adaptada à área disponível. O resumo recolhido mostra o ícone escolhido. Preservar os identificadores anteriores e a opção padrão.
2. Incluir Grupo de pessoas, Dinheiro, Cartão, Pix, Boleto, Galeria privada, Escola, Corrida, Formatura, Busca facial, WhatsApp, Troféu, Calendário, Vídeo, Nuvem e Presente na biblioteca compartilhada de apresentação. Manter a lista permitida na API e gravar o identificador junto ao texto no JSON existente. Usar os tokens de cor do catálogo nos desenhos.
3. Conferir antes do envio o par preço/moeda, o código ISO de três letras, o preço exigido na ativação e os limites inteiros já aplicados pelo servidor. Oferecer BRL como exemplo para valores em reais, preservando o preenchimento explícito de preço e moeda definido em `add-photographer-credit-wallet`.
4. Publicar a API capaz de ler e gravar os identificadores antes de disponibilizar a grade ampliada no frontend. Um frontend antigo ainda pode ler e mostrar a confirmação padrão para um identificador novo. Preservar a API compatível em eventual reversão do frontend após gravações com os novos identificadores.

## Risks / Trade-offs

- A grade reúne mais opções na mesma tela. O controle expansível mantém o formulário compacto e o navegador cuida da seleção por teclado.
- Trabalhar com fixtures sintéticas para validar criação, edição, autorização e persistência.
