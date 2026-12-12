# Spec Delta

## ADDED Requirements

### Requirement: Textos comerciais editáveis por pacote

O Console do Proprietário SHALL permitir criar e editar, por pacote de créditos, nome, descrição, lista ordenada de benefícios, texto do selo de destaque e rótulo do botão de compra. Benefícios, selo e rótulo SHALL ser opcionais e aceitos somente como texto simples com limites validados no servidor.

#### Scenario: O proprietário configura pacotes diferentes

- **WHEN** o proprietário salva textos distintos em dois pacotes com a confirmação exigida
- **THEN** o formulário recarrega os valores de cada pacote e o catálogo retorna os valores próprios de cada oferta elegível

#### Scenario: O proprietário limpa campos opcionais

- **WHEN** o proprietário remove benefícios, selo ou rótulo previamente definidos e salva
- **THEN** o campo fica sem personalização e o respectivo pacote volta à apresentação padrão para esse campo

#### Scenario: Textos inválidos

- **WHEN** a solicitação contém tipo inválido, texto acima do limite ou quantidade excessiva de benefícios
- **THEN** a API rejeita a mutação e preserva os dados do pacote

### Requirement: Escolha de ícone por benefício do pacote

O Console do Proprietário SHALL oferecer um seletor de ícones com nomes e prévia visual em cada benefício. O ícone SHALL ser opcional e a API SHALL aceitar somente identificadores do conjunto disponibilizado pela plataforma. A escolha SHALL ser gravada junto ao texto do benefício.

#### Scenario: O proprietário escolhe ícones distintos

- **WHEN** o proprietário seleciona ícones diferentes para dois benefícios de um pacote e salva com a confirmação exigida
- **THEN** ao reabrir o pacote, cada benefício mostra o texto e o ícone que foram gravados juntos
- **AND** alterar um ícone preserva as escolhas dos demais benefícios e pacotes

#### Scenario: O proprietário usa o ícone padrão

- **WHEN** o proprietário cria um benefício sem escolher um ícone ou volta à opção padrão
- **THEN** o catálogo mostra o ícone padrão ao lado do benefício

#### Scenario: Ícone fora do conjunto disponível

- **WHEN** a API recebe um identificador de ícone fora das opções disponíveis
- **THEN** rejeita a gravação sem alterar a apresentação do pacote

### Requirement: Proteção das alterações de apresentação do pacote

A gravação dos textos e dos ícones SHALL usar a mesma autorização de proprietário, reautenticação, auditoria e idempotência do cadastro comercial. A presença ou ausência dos novos campos SHALL ser compatível com as requisições de versões anteriores.

#### Scenario: Conta sem autorização tenta editar

- **WHEN** um fotógrafo ou operador tenta gravar diretamente, ou o proprietário tenta iniciar a mutação sem a reautenticação exigida
- **THEN** o servidor recusa a gravação sem alterar o pacote

#### Scenario: Repetição ou alteração do conteúdo de uma operação

- **WHEN** a mesma operação e o mesmo conteúdo são reenviados
- **THEN** a resposta indica a repetição sem gravar novamente
- **AND** reutilizar o identificador da operação com conteúdo diferente é recusado

#### Scenario: Atualização de um cliente anterior

- **WHEN** uma versão anterior do formulário atualiza um pacote sem enviar campos novos
- **THEN** os textos opcionais previamente configurados são preservados e uma repetição válida de uma operação anterior continua reconhecível
