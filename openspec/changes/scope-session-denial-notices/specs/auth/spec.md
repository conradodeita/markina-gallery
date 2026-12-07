## ADDED Requirements

### Requirement: Aviso contextual de recusa

O sistema SHALL revalidar a sessão após recusa. Um 403 de leitura isolado, com sessão ainda válida, SHALL ficar com a superfície que fez a requisição.

#### Scenario: Comportamento da interface
- **WHEN** o usuário acessa a superfície afetada
- **THEN** Uma leitura retorna 403 e a revalidação é bem-sucedida: conteúdo permanece sem alerta global. Se a própria checagem de sessão confirmar recusa ou papel incompatível, o conteúdo privado é retirado e o aviso aparece.
