# Spec Delta

## ADDED Requirements

### Requirement: Ensaio da promoção aditiva do login incorporado

O ensaio SHALL exigir inventário compatível, preservação de recuperação e drenagem dos escritores antes da expansão. O estado de banco MUST ser reconciliado antes de voltar a servir tráfego após falha.

#### Scenario: Promoção sintética completa

- **WHEN** uma fixture confirma o inventário e os gates de promoção
- **THEN** a expansão antecede API e worker, frontend e proxy
- **AND** somente a verificação final permite liberar tráfego

#### Scenario: Reversão após expansão

- **WHEN** a promoção falha e 0139 ficou aplicada
- **THEN** a reversão preserva 0139 e exige evidência de compatibilidade dos binários anteriores
- **AND** estado desconhecido ou sem evidência impede reabrir o tráfego

#### Scenario: Evidência offline vinculada ao release

- **WHEN** o operador valida o recibo, pacote e inventário para o ensaio
- **THEN** o ensaio confere os fingerprints, o SHA e as revisões de origem e destino
- **AND** a compatibilidade de reversão exige evidência correspondente aos IDs exatos da API, frontend, worker e proxy anteriores

#### Scenario: Evidência ligada às execuções protegidas

- **WHEN** o operador referencia a preparação, o inventário e a aprovação pelo número da execução
- **THEN** a validação de proveniência exige o workflow esperado, o mesmo SHA atual da main e o artefato vigente de uma execução manual bem-sucedida

#### Scenario: Seleção para exportação protegida

- **WHEN** um fluxo protegido solicita a imagem anterior de um papel inventariado
- **THEN** o exportador confere o fingerprint atual, ID e plataforma antes de emitir somente o arquivo da imagem
- **AND** o fluxo deve obter autorização específica para transferir a imagem revisada

#### Scenario: Recebimento da imagem no runner descartável

- **WHEN** o runner ARM64 recebe a imagem de referência de um transporte protegido
- **THEN** a carga no Docker SHALL aguardar o sucesso do transporte, inclusive da revalidação do inventário no host
- **AND** o runner SHALL exigir o ID esperado ausente antes da carga, conferir o ID e a plataforma depois dela e descartar o arquivo temporário em qualquer resultado

#### Scenario: Autorização do comando restrito

- **WHEN** uma conexão solicita exportação de referência
- **THEN** a entrada forçada SHALL aceitar somente um papel e o ID, SHA, fingerprint e run da política vigente instalada pelo operador
- **AND** comando livre, argumento adicional, política ausente ou expirada e divergência de identidade SHALL ser recusados antes do primeiro byte de imagem

#### Scenario: Execução protegida do smoke com imagens exatas

- **WHEN** o operador solicita manualmente o smoke sob o ambiente protegido da main
- **THEN** o workflow SHALL verificar o CI e a origem e o vínculo do inventário, pacote e recibo para o SHA atual antes de usar SSH
- **AND** SHALL aceitar somente um run autorizado pelo comando forçado, executar com PostgreSQL sintético na rede interna e publicar somente evidência sanitizada
