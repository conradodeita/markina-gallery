## ADDED Requirements

### Requirement: Consumo histórico informativo na carteira do proprietário

O sistema SHALL exibir na carteira própria do proprietário, no contexto do extrato, um resumo identificado como informativo do consumo equivalente dos uploads elegíveis anteriores à conversão. A apuração SHALL ser limitada ao tenant próprio, usar um marco de corte estável e registrar a regra de elegibilidade e apuração. O resumo MUST ficar fora do saldo, das reservas, das concessões utilizáveis e dos débitos financeiros.

#### Scenario: Proprietário consulta o acervo existente após a conversão

- **WHEN** o proprietário abre seu extrato após a conversão com a apuração histórica concluída
- **THEN** o sistema exibe a quantidade elegível e os créditos equivalentes com a indicação de que o histórico é informativo
- **AND** o saldo disponível inicial é exibido como `0,00` mesmo quando há consumo histórico

#### Scenario: Reexecução da abertura

- **WHEN** o procedimento de abertura é reexecutado para a mesma conversão
- **THEN** o sistema preserva a apuração anterior e apresenta um único resumo, sem novo efeito no saldo

### Requirement: Saldo inicial zero na carteira própria

A abertura da carteira finita própria SHALL exigir saldo comprovadamente zero antes da conversão e SHALL partir de zero créditos disponíveis. Se houver saldo anterior diferente de zero, a operação SHALL parar para reconciliação, preservando os lançamentos existentes.

#### Scenario: Primeiro upload com saldo zero

- **WHEN** o proprietário inicia um novo upload elegível sem saldo disponível após a conversão
- **THEN** o sistema aplica a regra de saldo insuficiente de uma carteira finita
- **AND** uma concessão explícita posterior permite novo upload conforme os contratos vigentes de saldo e onboarding

### Requirement: Concessão manual exclusiva do proprietário

A concessão manual SHALL exigir autorização como proprietário da plataforma e confirmação pelo fluxo auditado existente, tanto para a carteira própria quanto para a carteira de outro tenant. A compra regular de créditos do fotógrafo continua sujeita ao contrato de checkout vigente.

#### Scenario: Fotógrafo tenta conceder créditos à própria carteira

- **WHEN** um fotógrafo sem a função de proprietário tenta executar a concessão manual pelo console ou pela API
- **THEN** a ação é indisponível ou negada
- **AND** a carteira e o extrato permanecem sem lançamento dessa tentativa
