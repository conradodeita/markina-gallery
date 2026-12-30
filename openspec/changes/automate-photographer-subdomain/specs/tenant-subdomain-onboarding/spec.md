## MODIFIED Requirements

### Requirement: Reserva separada de prontidão

A confirmação de um nome novo SHALL reservar e ativar o hostname em uma transação para a conta elegível verificada. A UI SHALL oferecer o acesso HTTPS quando pronto. Reservas históricas SHALL permanecer sob o fluxo do Console, sem promoção em massa. O fluxo SHALL NOT alterar DNS ou compartilhar sessões entre hosts.

#### Scenario: Nome disponível

- **WHEN** o fotógrafo verificado confirma um nome disponível
- **THEN** o endereço SHALL ficar pronto e o portal SHALL exibir Entrar no painel.

#### Scenario: Nome escolhido antes da infraestrutura

- **WHEN** uma conta possui uma reserva anterior
- **THEN** o estado reservado SHALL permanecer até a liberação pelo Console, sem expor links públicos.

### Requirement: Comunicação clara do link da marca

A interface SHALL identificar a escolha como o link ou URL da marca do fotógrafo, sem usar “endereço” isoladamente de modo que possa ser confundido com endereço físico. O aviso do primeiro acesso SHALL compartilhar o alinhamento horizontal do conteúdo administrativo e manter texto e ação legíveis em telas estreitas.

#### Scenario: Fotógrafo entende qual endereço está escolhendo

- **WHEN** o fotógrafo vê o aviso ou a etapa de reserva em Configurações
- **THEN** o sistema SHALL explicar que o nome escolhido formará um link sob pickyourpic.com.br
- **AND** rótulos, prévia, confirmação e estados SHALL usar linguagem de link/URL coerente
- **AND** o aviso SHALL alinhar-se ao conteúdo do painel em desktop e mobile

#### Scenario: Confirmação do link definitivo no portal

- **WHEN** o fotógrafo escolhe o prefixo no portal de cadastro
- **THEN** a tela SHALL mostrar uma prévia do endereço completo e, antes do botão de ativação, informar que seus clientes usarão esse endereço e que ele será definitivo após a ativação.
- **AND** a prévia e o aviso SHALL permanecer legíveis em telas estreitas e nos temas claro e escuro.

## ADDED Requirements

### Requirement: Aviso de primeiro acesso ao proprietário

O sistema SHALL enfileirar um único aviso por inscrição no primeiro login administrativo bem-sucedido pelo próprio hostname ativado automaticamente. O destinatário SHALL ser o proprietário verificado da plataforma. A entrega SHALL reutilizar a fila de e-mail e validar a identidade do destinatário.

#### Scenario: Primeiro login e retorno

- **WHEN** o fotógrafo conclui o login pelo próprio hostname pronto, inclusive quando houver TOTP
- **THEN** o sistema SHALL enfileirar o aviso uma vez.
- **AND** login no portal, credenciais rejeitadas e logins posteriores SHALL NOT gerar aviso adicional.

### Requirement: Inventário protegido do candidato

O executor SHALL vincular os digests ARM64 da API, frontend e worker ao estado observado no Oracle e emitir um fingerprint sem expor a configuração privada.

#### Scenario: Candidato e serviços conferem

- **WHEN** as três imagens correspondem à revisão aprovada e os serviços ativos conferem
- **THEN** o executor SHALL emitir o recibo com o fingerprint sem alterar rotas ou contêineres.

#### Scenario: Preparação com estado divergente

- **WHEN** o fingerprint aprovado diverge da leitura atual ou o inventário protegido não concluiu com sucesso
- **THEN** a preparação SHALL recusar a emissão do recibo.

#### Scenario: Recibo de preparação validado pelo publicador

- **WHEN** a preparação protegida bem-sucedida fornece um único recibo para o candidato
- **THEN** o publicador SHALL verificar os digests e o fingerprint antes de atualizar qualquer serviço.

#### Scenario: Troca e reversão do worker

- **WHEN** o worker candidato usa um digest diferente do ativo
- **THEN** a troca SHALL validar cada identidade pelo digest esperado e manter um único consumidor ativo durante a promoção e a reversão.
