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

### Requirement: Promoção protegida do primeiro acesso

O executor SHALL promover os candidatos privados verificados somente com o recibo de preparação, a CI verde e a aprovação protegida correspondentes.

#### Scenario: Promoção verificada

- **WHEN** o inventário e o recibo conferem e os candidatos estão saudáveis
- **THEN** a troca SHALL encaminhar portal, Markina e wildcard ao proxy candidato, com o cadastro aberto.
- **AND** SHALL provar a chegada aos candidatos e confirmar o bloqueio do hostname de sonda existente.

#### Scenario: Falha durante a troca

- **WHEN** uma escrita ou verificação falha depois do início da troca
- **THEN** o executor SHALL restaurar os destinos registrados e verificar a configuração recuperada.
- **AND** SHALL preservar os contêineres, a VM e os recibos.
