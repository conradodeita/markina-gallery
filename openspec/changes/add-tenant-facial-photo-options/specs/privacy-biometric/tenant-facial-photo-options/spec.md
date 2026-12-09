## ADDED Requirements

### Requirement: Preferências de referência facial isoladas por tenant

**Configurações → Funcionalidades** SHALL permitir que o administrador ativo leia e salve, para seu próprio tenant, duas preferências independentes: escolher foto do dispositivo e tirar foto com a câmera. Ambas SHALL iniciar habilitadas para tenants existentes e novos. O servidor SHALL resolver o tenant pela sessão autenticada e registrar somente a alteração administrativa e os valores das preferências.

#### Scenario: Fotógrafo altera as opções da sua conta

- **WHEN** o administrador salva uma ou ambas as preferências
- **THEN** o painel confirma o valor persistido e as galerias autorizadas do mesmo tenant passam a oferecer as opções correspondentes
- **AND** a configuração dos demais tenants permanece independente

#### Scenario: Sessão sem permissão ou de outra conta

- **WHEN** um cliente, visitante ou administrador sem vínculo com o tenant tenta consultar ou alterar as preferências administrativas
- **THEN** o servidor SHALL impedir acesso e alteração da configuração alheia

### Requirement: Opções de foto exibidas apenas quando habilitadas

O painel facial da galeria autorizada SHALL mostrar apenas as ações compatíveis com as preferências efetivas. A ação de câmera SHALL usar o fluxo de captura guiado, sem redirecionar para o seletor quando este estiver desligado. A escolha de foto usa o seletor de arquivos do dispositivo. O controle aplica-se aos caminhos do aplicativo. Ele não certifica a origem física dos bytes nem remove opções nativas do seletor do sistema.

#### Scenario: Apenas câmera habilitada

- **WHEN** o tenant desabilita a escolha de foto do dispositivo e mantém a câmera habilitada
- **THEN** a cliente pode tirar uma foto pela captura guiada e iniciar a busca com o consentimento vigente
- **AND** a aplicação não oferece seletor de arquivos, incluindo no erro ou na indisponibilidade da câmera

#### Scenario: Apenas seleção de arquivo habilitada

- **WHEN** o tenant desabilita a câmera e mantém a escolha de foto do dispositivo habilitada
- **THEN** a cliente pode selecionar e enviar uma foto pelo seletor com o consentimento vigente
- **AND** a aplicação não apresenta nem aciona seu fluxo de captura guiada

#### Scenario: Ambas as formas de referência desligadas

- **WHEN** a busca direta está disponível para a galeria e o tenant desabilita escolha de arquivo e câmera
- **THEN** a interface substitui a ação de referência no topo por “Encontre a primeira foto, em seguida clique no rosto para encontrar as demais fotos”
- **AND** a consulta por clique permanece no caminho existente, sujeita às mesmas regras de disponibilidade e autorização

#### Scenario: Consulta já admitida ou resultado existente

- **WHEN** as preferências mudam após a admissão de uma consulta
- **THEN** a cliente mantém acesso permitido ao progresso, resultado, cancelamento e exclusão da consulta existente
- **AND** as ações para iniciar outra consulta com foto respeitam as preferências atuais

### Requirement: Servidor valida o caminho da nova referência

O servidor SHALL validar o caminho informado pelo fluxo oficial de envio contra a configuração atual da conta e SHALL negar nova referência quando o caminho estiver desabilitado. A API SHALL rejeitar valor inválido e aceitar chamadas legadas sem caminho apenas quando ambas as opções estiverem habilitadas. Todo caminho permitido mantém os controles atuais de autenticação, vínculo, consentimento, política, rollout, limite, retenção e revogação.

#### Scenario: A preferência muda com o diálogo aberto

- **WHEN** a cliente tenta enviar uma nova foto pelo caminho que o fotógrafo desabilitou
- **THEN** o servidor recusa antes de persistir referência, criar consentimento, enfileirar busca ou substituir outra consulta
- **AND** a interface atualiza as ações disponíveis e descarta o arquivo pendente daquele caminho

#### Scenario: Consulta por região independe das opções de foto

- **WHEN** uma cliente autenticada e vinculada solicita busca por uma região válida, em qualquer combinação das duas preferências
- **THEN** a busca segue o contrato atual de consulta direta e os mesmos controles do índice e do tenant
