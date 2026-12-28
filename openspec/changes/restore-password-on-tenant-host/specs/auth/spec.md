## ADDED Requirements

### Requirement: Recuperação de senha no endereço liberado do tenant

A recuperação por e-mail de toda conta administrativa de tenant com e-mail verificado SHALL funcionar no subdomínio HTTPS liberado do próprio tenant, inclusive para novos tenants assim que seu endereço for liberado. O sistema SHALL resolver esse endereço a partir do tenant em cada solicitação. A resposta SHALL ser neutra. O link MUST exigir o mesmo hostname e o vínculo administrativo ativo na redefinição.

#### Scenario: Recuperação no endereço da conta

- **WHEN** o fotógrafo solicita a recuperação pela origem exata do seu subdomínio liberado
- **THEN** o sistema SHALL enviar ao e-mail verificado um link de uso único no próprio subdomínio.

#### Scenario: Endereço ou conta divergente

- **WHEN** o e-mail pertence a outro tenant, ou o endereço não está liberado
- **THEN** o sistema MUST impedir a emissão pelo subdomínio informado.
- **AND** MUST rejeitar o resgate em outro hostname sem consumir o token.

#### Scenario: Compatibilidade com a recuperação anterior

- **WHEN** uma conta sem subdomínio liberado solicita recuperação em uma origem central autorizada ou usa um link legado ainda válido
- **THEN** o fluxo SHALL preservar os controles de autenticação existentes.

#### Scenario: Conta de tenant anterior ao cadastro público

- **WHEN** um administrador com e-mail verificado recupera o acesso pelo subdomínio de seu tenant já liberado
- **THEN** a operação SHALL funcionar independentemente da origem da conta.
- **AND** SHALL exigir o autenticador ou código de recuperação se o TOTP estiver ativo, inclusive nas contas legadas que solicitam um link pelo subdomínio.

#### Scenario: Recuperação iniciada no portal público

- **WHEN** o fotógrafo de um tenant ativo e com endereço pronto escolhe Esqueci minha senha no modal do portal
- **THEN** o portal SHALL solicitar apenas o e-mail e apresentar uma confirmação neutra.
- **AND** a API SHALL determinar o subdomínio a partir da conta verificada e enviar o link de redefinição nesse endereço, sem revelar o tenant ou o hostname na resposta.
- **AND** a mesma conta SHALL poder usar a recuperação a partir de seu próprio subdomínio.
