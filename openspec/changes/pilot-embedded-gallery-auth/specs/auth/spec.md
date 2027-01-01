# Spec Delta

## ADDED Requirements

### Requirement: Incorporação opcional de login por galeria

O sistema SHALL disponibilizar incorporação desativada por padrão e configurável pelo fotógrafo autorizado a administrar a galeria, com uma origem HTTPS explícita por galeria ativa no modo Padrão.

#### Scenario: Fotógrafo habilita incorporação

- **WHEN** o fotógrafo habilita a opção para uma galeria elegível com link ativo e informa a origem HTTPS válida
- **THEN** o sistema disponibiliza um trecho para incorporar o modal e um botão alternativo para o link atual da mesma galeria

#### Scenario: Configuração não autorizada ou inválida

- **WHEN** um administrador sem permissão para a galeria ou uma configuração com origem inválida ou curinga tenta ativar a incorporação
- **THEN** o sistema rejeita a alteração e preserva a configuração anterior

#### Scenario: Incorporação desativada ou galeria inelegível

- **WHEN** a incorporação é desativada, a galeria deixa o modo Padrão ou o link associado deixa de ser válido
- **THEN** o sistema bloqueia novas autenticações pelo modal e a conclusão de tentativas incorporadas pendentes
- **AND** o acesso direto continua submetido às regras vigentes da galeria e do link

### Requirement: Autenticação contextual no modal incorporado

O sistema SHALL servir o modal somente para incorporação pela origem autorizada e aplicar à autenticação incorporada as regras existentes de elegibilidade, OTP, vínculo, auditoria e limitação de abuso da galeria.

#### Scenario: Origem diferente da autorizada

- **WHEN** outra origem, inclusive um subdomínio não cadastrado, tenta incorporar o modal
- **THEN** o navegador impede sua exibição e o site não recebe informações sobre clientes ou sessões

#### Scenario: Cliente novo ou já vinculado

- **WHEN** uma pessoa valida o OTP no modal autorizado e conclui a entrada na página principal, com confirmação explícita caso haja outra sessão de cliente ativa
- **THEN** o Pick-your-Pic aplica as regras do modo Padrão e abre a galeria correspondente com uma sessão de cliente no seu próprio domínio, sem exigir outro OTP enquanto a autorização estiver válida
- **AND** nenhum nome, telefone, OTP ou credencial de sessão é entregue ao site que incorpora o modal

#### Scenario: Contexto inválido durante a autenticação

- **WHEN** o contexto incorporado está expirado, foi revogado, já foi consumido ou pertence a outra galeria ou tenant
- **THEN** o sistema rejeita a operação sem estabelecer sessão ou conceder acesso pelo contexto inválido

### Requirement: Alternativa de acesso direto à galeria

O sistema SHALL oferecer acesso pelo link atual da galeria independentemente da capacidade do navegador ou do site de carregar o modal.

#### Scenario: Modal indisponível

- **WHEN** o site ou navegador bloqueia o modal ou o visitante prefere abrir a galeria diretamente
- **THEN** o botão fora do modal abre o link atual e segue o fluxo normal de acesso da galeria

### Requirement: Abertura da galeria após o OTP

O modal SHALL enviar o OTP para validação ao completar o campo e tentar abrir automaticamente a galeria no Pick-your-Pic após a validação.

#### Scenario: Navegador impede a abertura automática

- **WHEN** o OTP foi validado e o navegador impede a transição automática
- **THEN** o modal oferece **Continuar para a galeria** e permite concluir a entrada sem outro OTP enquanto a autorização estiver válida

#### Scenario: Autorização expira antes da conclusão

- **WHEN** a autorização emitida após a validação do OTP expira antes da conclusão, inclusive enquanto o cliente aguarda para continuar ou confirmar a troca de conta
- **THEN** o Pick-your-Pic informa que o prazo expirou, oferece **Solicitar novo código** para reiniciar a validação e **Abrir galeria** para seguir pelo link direto enquanto ele estiver válido
- **AND** a tentativa expirada não cria cadastro, vínculo ou registro de primeiro acesso nem altera a sessão anterior

### Requirement: Confirmação de troca de conta de cliente

O Pick-your-Pic SHALL pedir confirmação na página principal antes de substituir uma sessão ativa de outro cliente pela identidade verificada no modal.

#### Scenario: OTP válido com outra conta aberta

- **WHEN** o OTP é validado e existe uma sessão ativa de outro cliente
- **THEN** a entrada fica pendente até a confirmação explícita da troca, preservando a sessão anterior enquanto aguarda

#### Scenario: Sessão ausente ou da mesma identidade

- **WHEN** não há sessão de cliente ativa ou a sessão corresponde à identidade verificada
- **THEN** o sistema conclui sem confirmação de troca e reaproveita a sessão se ela já corresponder à identidade verificada
- **AND** sem sessão reconhecida, aplica a política vigente de criação de sessão de cliente, inclusive quando o app instalado usa uma sessão distinta

#### Scenario: Sessão administrativa ativa

- **WHEN** a página principal reconhece uma sessão administrativa ativa no mesmo endereço
- **THEN** o modal não conclui a entrada nem substitui a sessão administrativa e orienta concluir em outro perfil de navegador ou em janela privativa

#### Scenario: Cliente confirma a troca

- **WHEN** existe uma sessão de outro cliente e o visitante confirma a troca
- **THEN** o sistema conclui a entrada com a identidade verificada pelo OTP

#### Scenario: Cliente cancela ou abandona a entrada

- **WHEN** o visitante cancela a troca ou abandona o fluxo antes da conclusão
- **THEN** o sistema preserva a sessão anterior, se houver, sem criar cadastro, vínculo ou registro de primeiro acesso para a tentativa
- **AND** ao cancelar, invalida a tentativa

### Requirement: Aviso de republicação após substituição do link

O painel SHALL avisar o fotógrafo sobre a republicação do trecho ao substituir o link de uma galeria com incorporação habilitada.

#### Scenario: Antes e depois da substituição

- **WHEN** o fotógrafo inicia a substituição do link
- **THEN** o painel avisa antes da confirmação que o modal e o botão já publicados deixarão de funcionar
- **AND** após confirmar a troca, o painel mantém visíveis a instrução para atualizar o site e a ação **Copiar novo trecho**, inclusive ao voltar ao painel
- **AND** o fotógrafo é responsável por substituir o trecho publicado no seu site
