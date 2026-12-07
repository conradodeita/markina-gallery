## ADDED Requirements

### Requirement: Organização e vínculo sem deslocamento responsivo

O editor SHALL manter controles, prévia e orientação da Organização das pastas dentro do painel da etapa 04. Na etapa 05, nomes longos SHALL poder quebrar sem comprimir ou deslocar Vincular/Editar para fora do card. O layout SHALL preservar nome completo, controles e navegação em desktop e celular.

#### Scenario: Organização no desktop
- **WHEN** o fotógrafo abre a etapa 04 em uma tela de PC
- **THEN** a orientação ocupa linha própria dentro do painel, junto ao controle e à prévia, sem sobrepor a criação de pasta

#### Scenario: Nome longo na vinculação
- **WHEN** a etapa 05 lista uma cliente com nome longo
- **THEN** apresenta nome completo e ações acessíveis dentro do card, permitindo quebra de linhas sem comprimir os botões
