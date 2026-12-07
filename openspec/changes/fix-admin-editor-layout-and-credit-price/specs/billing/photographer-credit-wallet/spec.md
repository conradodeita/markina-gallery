## ADDED Requirements

### Requirement: Preço de pacote em unidade monetária decimal

O formulário de criação/edição de pacote SHALL receber e exibir preço opcional em unidade monetária com vírgula e duas casas decimais, sem pedir centavos ao proprietário. A API SHALL continuar recebendo centavos inteiros. Vazio SHALL continuar `null`; preço informado inválido, zero ou negativo SHALL impedir envio sem alterar o pacote.

#### Scenario: Criar com moeda
- **WHEN** o proprietário informa `1,00`, `2,00` ou `10,50`
- **THEN** a requisição envia respectivamente `100`, `200` ou `1050` em `price_cents`, mantendo autenticação e demais campos

#### Scenario: Editar preço existente
- **WHEN** o proprietário edita pacote de preço `1050` centavos
- **THEN** o formulário apresenta `10,50`, e salvar sem mudar o preço preserva `1050`

#### Scenario: Preço opcional ou inválido
- **WHEN** o preço está vazio ou contém valor inválido/não positivo
- **THEN** vazio envia `null` e valor inválido/não positivo informa erro sem envio financeiro
