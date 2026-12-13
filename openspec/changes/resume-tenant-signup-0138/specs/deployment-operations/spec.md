## ADDED Requirements

### Requirement: Retomada protegida da publicação após recuperar a revisão 0138

A retomada SHALL verificar o journal de recuperação concluído, a revisão 0138 com cadastro fechado, o inventário atualizado, as imagens exatas, a revisão executora com CI aprovada e a autorização específica. A retomada MUST preservar a revisão 0138 e o journal anterior.

#### Scenario: Retomada autorizada com schema preservado

- **WHEN** a recuperação foi verificada e todos os vínculos da nova execução conferem
- **THEN** a publicação troca API e web e confirma o retorno dos workers sem executar nova migração

#### Scenario: Sonda temporariamente indisponível após troca

- **WHEN** uma sonda de prontidão sofre falha transitória durante a troca
- **THEN** o executor repete a verificação dentro de prazo limitado, publica o resultado sanitizado e exige saúde local e pública para confirmar a troca

#### Scenario: Evidência ou aprovação divergente

- **WHEN** o journal, a revisão, o inventário, as imagens, a proveniência ou a autorização divergem
- **THEN** a execução recusa a retomada antes de alterar serviços
