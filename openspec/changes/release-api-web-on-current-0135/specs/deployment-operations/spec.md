## ADDED Requirements

### Requirement: Publicação de API e web no schema 0135 em uso

O perfil api-web SHALL recusar schema diferente de 0135, vincular a aprovação ao inventário e substituir somente API e web. MUST preservar o banco, as filas e os demais serviços.

#### Scenario: Publicação aprovada com schema já em 0135

- **WHEN** o operador aprova o inventário da revisão e os modelos permanecem iguais
- **THEN** a execução troca API e web, preserva os originais e verifica saúde, HTTPS e schema sem executar backup ou migração.
