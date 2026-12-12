# Spec Delta

## ADDED Requirements

### Requirement: Resumo da compra em diálogo temático

A seleção de um pacote elegível SHALL abrir o checkout atual em diálogo com acabamento translúcido e degradê da paleta vigente. O resumo SHALL usar o nome, a quantidade de créditos e o valor da compra preparados pelo servidor. O diálogo SHALL ser operável por teclado e toque, com foco visível e retorno ao acionador ao fechar.

#### Scenario: Entrada na carteira com uma compra ativa

- **WHEN** o fotógrafo abre Créditos e o servidor retorna uma compra preparada ou pendente
- **THEN** a carteira e o catálogo ficam disponíveis para navegação e a compra pode ser retomada pelo histórico
- **AND** o diálogo abre após a ação de retomar a compra

#### Scenario: O fotógrafo abre uma compra

- **WHEN** a preparação do pacote selecionado retorna com sucesso
- **THEN** o diálogo exibe o resumo autoritativo e os controles atuais do Mercado Pago
- **AND** a abertura do diálogo, por si só, não envia pagamento nem disponibiliza saldo

#### Scenario: O preço muda ou o pacote fica indisponível

- **WHEN** o catálogo em tela diverge dos dados do servidor no momento da preparação
- **THEN** a interface mostra o resumo retornado pelo servidor ou comunica a recusa da preparação, conforme a resposta
- **AND** compras já preparadas ou iniciadas mantêm o resumo persistido e seguem o fluxo atual de retomada e confirmação

#### Scenario: Tela baixa ou estreita no checkout

- **WHEN** o diálogo abre em uma tela estreita, em orientação horizontal ou com zoom
- **THEN** seu conteúdo tem rolagem interna e campos, controles de pagamento e saída continuam acessíveis sem rolagem horizontal

#### Scenario: O fotógrafo volta ao catálogo

- **WHEN** o fotógrafo fecha o diálogo por seu controle de saída ou pelo teclado
- **THEN** a interface volta para a origem da ação com foco restaurado e preserva o status da compra que já foi registrada

#### Scenario: O pagamento é confirmado pelo provedor

- **WHEN** o Mercado Pago confirma o pagamento conforme o contrato vigente
- **THEN** a interface apresenta o resultado retornado pelo servidor e a carteira reflete o saldo confirmado

#### Scenario: O pagamento não prevê parcelamento

- **WHEN** o catálogo ou o diálogo apresenta o preço da compra de créditos
- **THEN** exibe o valor aplicável e não acrescenta parcelas simuladas provenientes do modelo visual
