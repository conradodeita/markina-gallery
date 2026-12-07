## ADDED Requirements

### Requirement: Publicação protegida da foto de entrada

O canal SHALL aplicar apenas a migração 0135, validando origem 0134 e hash do arquivo, e trocar somente API e web sob aprovação vinculada ao inventário. Outros contêineres SHALL ser preservados. A recuperação SHALL restaurar os contêineres originais sem remover a expansão.

#### Scenario: Expansão e publicação aprovadas
- **WHEN** a janela tem CI, imagens compatíveis, prova de recuperação, inventário atual e revisão protegida
- **THEN** o canal aplica uma única expansão e verifica a saúde do par candidato, preservando os peers

#### Scenario: Divergência
- **WHEN** revisão, conteúdo ou inventário diverge
- **THEN** o canal recusa a operação antes dos efeitos correspondentes

#### Scenario: Evidência de recuperação imediatamente anterior
- **WHEN** a publicação revalida o inventário e recebe aprovação para a janela
- **THEN** o executor MUST confirmar a leitura verificada de um backup consistente de 0134 antes de qualquer alteração no schema
- **AND** a recuperação de contêineres exige fingerprint e revisão próprios e mantém a expansão aditiva
