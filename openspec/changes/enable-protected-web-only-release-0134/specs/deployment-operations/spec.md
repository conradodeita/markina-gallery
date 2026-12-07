## ADDED Requirements

### Requirement: Publicação web-only por identidade atual

O canal SHALL publicar exclusivamente a web de fonte integrada e aprovada, usando artifact ARM64 imutável e fonte de suporte verificada separadamente. Inventário SHALL vincular origem ativa, imagem candidata, configuração e peers a fingerprint, sem mutação ou dados reais. Publicação SHALL exigir revisão protegida, lock comum e revalidação antes de efeitos.

#### Scenario: Fonte web compatível
- **WHEN** o operador prepara produto com mudanças frontend e backend/configuração de runtime inalterados desde a fonte ativa
- **THEN** o canal admite o artifact de web verificado, preservando API, banco, carteira, workers, proxy, volumes e terceiros

#### Scenario: Web com projeto gerado pela publicação anterior
- **WHEN** a web operacional exata usa `markina-gallery` ou `markina-gallery-app-<32 hex>` como projeto, conforme a ponte existente
- **THEN** o inventário aceita e preserva essa identidade, vinculando o valor real ao fingerprint sem renomear ou recriar o projeto
- **AND** projetos terceiros, prefixos arbitrários e serviço diferente de web são recusados antes de mutação

#### Scenario: Divergência antes da troca
- **WHEN** fonte, artifact, aprovação, imagem, configuração, lock ou peer diverge do inventário
- **THEN** o canal recusa a publicação antes de parar a web, sem enfraquecer gates de outros canais

#### Scenario: Preparação do artifact no host
- **WHEN** o operador autoriza importar o pacote antes do inventário
- **THEN** a etapa `stage` exige aprovação protegida vinculada ao hash do manifesto, valida arquivo e fonte sob lock, importa somente a tag isolada e comprova todos os contêineres inalterados
- **AND** `inventory` permanece sem importar imagens, gravar estado ou adquirir/criar lock

### Requirement: Recuperação web-only pelo contêiner original

O canal SHALL registrar intenções e identidades de forma durável antes dos efeitos e preservar o contêiner web original para recuperação. Falhas SHALL manter evidências sem rollback silencioso. Recuperação SHALL exigir inventário e aprovação próprios, restaurar o ID original e preservar peers. Criação sem ID confirmado ou identidade desconhecida SHALL bloquear compensação automática.

#### Scenario: Falha após troca confirmada
- **WHEN** a candidata identificada não fica saudável ou não passa o smoke
- **THEN** o journal permite inventariar e autorizar o retorno ao contêiner original, sem restaurar dados nem recriar dependências

#### Scenario: Criação incerta
- **WHEN** a criação foi tentada mas o ID da candidata não foi registrado, ou o nome está ocupado por contêiner desconhecido
- **THEN** a recuperação é recusada antes de mutação e preserva os registros para investigação
