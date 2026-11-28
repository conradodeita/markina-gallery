## ADDED Requirements

### Requirement: Apresentação responsiva das operações globais de créditos

O sistema SHALL organizar catálogo, carteiras e revisão do proprietário em painéis responsivos, preservando os campos, estados e confirmações das operações autorizadas. O fluxo do fotógrafo SHALL manter seus controles próprios.

#### Scenario: Proprietário configura um pacote

- **WHEN** o proprietário autorizado cria ou edita um pacote
- **THEN** a interface mantém a configuração comercial separada da confirmação da operação e apresenta o resultado retornado

#### Scenario: Proprietário revisa uma carteira ou compra

- **WHEN** o proprietário abre uma carteira ou um item de revisão financeira
- **THEN** a apresentação identifica o alvo, seu estado e as ações disponíveis, preservando as confirmações da operação
