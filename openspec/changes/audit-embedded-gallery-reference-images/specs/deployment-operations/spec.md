# Spec Delta

## ADDED Requirements

### Requirement: Auditoria local das imagens de referência do login incorporado

O workflow SHALL executar manualmente na main com ambiente protegido e validar a evidência de CI e o inventário. O coletor SHALL revisar exclusivamente os IDs ativos da API, web, worker e proxy interno, executar a leitura sequencialmente no próprio host e retornar somente evidência sanitizada.

#### Scenario: Verificação da configuração e das camadas

- **WHEN** as imagens correspondem ao inventário aprovado
- **THEN** a cobertura MUST vincular o conteúdo da configuração e de cada camada ao ID e aos DiffIDs exatos
- **AND** o resultado registra a origem declarada e as categorias de indícios sem incluir valores, nomes de arquivos ou bytes das imagens

#### Scenario: Auditoria incompleta

- **WHEN** ocorre deriva, falha de leitura ou falta uma camada ou configuração esperada
- **THEN** a execução SHALL falhar sem produzir relatório de cobertura completa

#### Scenario: Execução sem transferência de imagens

- **WHEN** a auditoria é executada
- **THEN** a leitura de arquivos das imagens e da configuração ocorre somente em memória e streams locais no host
- **AND** apenas o relatório sanitizado sai pelo canal SSH
- **AND** o coletor SHALL recusar armazenamento sem leitura suportada ou já autorizada e MUST NOT usar exportação que materialize imagens em disco
