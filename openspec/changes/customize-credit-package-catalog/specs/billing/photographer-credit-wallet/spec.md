# Spec Delta

## ADDED Requirements

### Requirement: Catálogo de créditos com a paleta do fotógrafo

A área Créditos SHALL exibir os pacotes ativos do catálogo autorizado em cartões responsivos com degradê e superfície translúcida. Os componentes SHALL acompanhar a paleta vigente do tenant e o modo Claro/Escuro, com contraste mínimo de 4,5:1 para texto normal e 3:1 para texto grande e indicadores essenciais.

#### Scenario: O fotógrafo troca a aparência

- **WHEN** um fotógrafo habilitado abre Créditos ou escolhe outra paleta ou modo no painel
- **THEN** bordas, superfícies, brilhos e ações refletem a aparência vigente, preservando o acabamento em degradê e a legibilidade
- **AND** uma paleta ausente ou inválida usa o fallback neutro previsto para o tenant

#### Scenario: O catálogo cabe no celular e no desktop

- **WHEN** a largura disponível comporta uma, duas ou até quatro colunas
- **THEN** a grade se ajusta ao espaço, mantém todos os pacotes acessíveis sem rolagem horizontal e alinha as ações na base dos cartões da mesma linha
- **AND** nomes, benefícios e selos longos continuam legíveis sem se sobrepor a preço, créditos ou ações

#### Scenario: Tela estreita, zoom e navegador sem desfoque

- **WHEN** o fotógrafo usa celular, tablet, desktop, zoom ou navegador sem suporte ao desfoque de fundo
- **THEN** cartões, conteúdo e ações se ajustam à largura disponível e mantêm um degradê legível da paleta vigente
- **AND** a compra pode ser acionada via toque ou teclado sem depender de hover

#### Scenario: Navegação e estados da interface

- **WHEN** o fotógrafo navega por teclado ou toque, consulta uma oferta indisponível ou ativa movimento reduzido
- **THEN** foco e disponibilidade são perceptíveis e transições decorativas respeitam a preferência de movimento reduzido

### Requirement: Conteúdo comercial por pacote no catálogo

Cada cartão SHALL mostrar o nome, o preço e a quantidade definidos para o pacote e exibir descrição, benefícios, selo e rótulo de compra conforme configuração do proprietário. Preço e créditos SHALL ser formatados a partir dos dados comerciais do servidor.

#### Scenario: O pacote tem textos personalizados

- **WHEN** a API do catálogo retorna um pacote ativo com textos configurados
- **THEN** a interface mostra seus próprios textos em linguagem simples, na ordem dos benefícios cadastrados, e o selo aplica destaque visual ao cartão
- **AND** estados de carregamento e indisponibilidade têm prioridade sobre o rótulo personalizado

#### Scenario: Ícones de quantidade de créditos e de benefícios

- **WHEN** o fotógrafo vê um pacote ativo
- **THEN** a faixa de quantidade de créditos exibe seu ícone fixo e cada benefício exibe o ícone escolhido para ele ou o ícone padrão
- **AND** os ícones acompanham a paleta vigente, ficam alinhados ao texto e preservam a leitura mesmo quando o benefício ocupa mais de uma linha
- **AND** leitores de tela anunciam os textos sem repetir os ícones decorativos

#### Scenario: O pacote é anterior à personalização

- **WHEN** um pacote ativo tem apenas os dados anteriores à mudança
- **THEN** o cartão mostra os dados existentes e o botão padrão “Comprar pacote”, omitindo os blocos opcionais sem valor

#### Scenario: Não há oferta elegível

- **WHEN** a lista autorizada de pacotes ativos está vazia
- **THEN** a interface mostra o estado vazio e nenhuma oferta de exemplo
