## ADDED Requirements

### Requirement: Primeiro acesso pelo endereço do fotógrafo

O portal SHALL permitir ao fotógrafo autenticado reservar o endereço da própria conta e acompanhar sua liberação. A promoção de reservado a pronto SHALL seguir o fluxo do proprietário.

#### Scenario: Conta recém-criada sem endereço

- **WHEN** a conta é criada e possui sessão válida no portal
- **THEN** o portal SHALL apresentar a escolha do endereço no lugar do link para o painel do domínio raiz.

#### Scenario: Endereço reservado ou pronto

- **WHEN** o fotógrafo retoma a própria conta com uma sessão válida
- **THEN** o portal SHALL mostrar o endereço reservado ou pronto sem criar outra conta.
- **AND** SHALL exibir Entrar no painel somente quando o endereço estiver pronto, apontando para o próprio subdomínio HTTPS.

#### Scenario: Sessão sem vínculo

- **WHEN** a solicitação não possui sessão válida do fotógrafo ou tenta acessar outro tenant
- **THEN** o portal SHALL recusar a reserva e preservar os vínculos existentes.
