# Spec Delta

## ADDED Requirements

### Requirement: Empacotamento isolado do hotfix de capas

O hotfix de capas SHALL poder ser empacotado separadamente da carteira, com fonte fixada, base de produção verificada, imagens API/web ARM64 e hashes verificáveis. O empacotamento SHALL NOT usar segredos operacionais, acessar dados reais, instalar perfil, publicar serviços ou executar migrations. Publicação SHALL exigir inventário atual, aprovação vinculada, journal e recuperação próprios.

#### Scenario: Preparar somente capas
- **WHEN** o job de empacotamento autorizado seleciona a fonte isolada das capas
- **THEN** verifica SHA, árvore e CI da fonte, integridade da base e identidade das imagens, sem incorporar código de carteira posterior à produção nem realizar mutação no host

#### Scenario: Fonte ou base divergente
- **WHEN** SHA, árvore, CI ou hash da base não correspondem às referências aprovadas
- **THEN** o empacotamento é recusado antes de gerar pacote elegível para publicação

### Requirement: Preservar capas no deploy posterior da carteira

Após publicar as capas, a carteira SHALL usar nova candidata que preserve os contratos do PR #514 e SHALL revalidar origem ativa, imagem API base, imagens de destino e fingerprint. O pacote antigo `41844a14` SHALL permanecer inelegível nessa sequência. Ancestralidade do suporte ou labels SHALL NOT substituir regressões e verificação do código nas imagens.

#### Scenario: Bundle antigo da carteira
- **WHEN** se tenta publicar o bundle da carteira preparado antes do hotfix sobre a origem atualizada
- **THEN** a publicação fica NO-GO e exige reconstrução/revalidação, preservando o hotfix em atendimento

#### Scenario: Carteira reconstruída
- **WHEN** a carteira usa fonte descendente da integração das capas ou equivalência comprovada dos contratos
- **THEN** executa regressões de capas e carteira na composição e confere código nas imagens, origem e fingerprints antes de solicitar a janela
