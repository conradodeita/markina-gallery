## ADDED Requirements

### Requirement: Foto de entrada por tenant

O sistema SHALL permitir ao administrador salvar uma foto da entrada do seu tenant e visualizar o enquadramento em Marca e aparência. A imagem SHALL usar a autorização existente da marca.

#### Scenario: Comportamento da interface
- **WHEN** o usuário acessa a superfície afetada
- **THEN** Com contexto de marca autorizado em PC ou tablet, a entrada usa o mesmo corte central da prévia. No layout de smartphone a foto não é requisitada. Em janelas típicas de PC/tablet a entrada inicial cabe a 100% de zoom. Formulários maiores mantêm rolagem natural.
