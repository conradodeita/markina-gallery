## ADDED Requirements

### Requirement: Monitor usa shell Stitch com contexto técnico

O Monitor SHALL reutilizar o shell Stitch responsivo com identificação técnica, navegação por teclado e controles de tema/sessão sem duplicação. A apresentação MUST preservar as capabilities técnicas e os contratos de métricas, árvore, incidentes e exportação, sem inferir autorização pelo papel de proprietário.

#### Scenario: Operador abre o Monitor
- **WHEN** acessa `/admin/system-monitor`
- **THEN** vê o enquadramento Stitch com contexto técnico, sem ações de criação de galeria nem concessão implícita de permissões

#### Scenario: Acesso técnico ausente
- **WHEN** a sessão não possui capabilities do Monitor
- **THEN** o shell não libera conteúdo protegido e o painel mantém o estado de autorização existente

#### Scenario: Coleta indisponível
- **WHEN** uma fonte não tem dados autorizados atuais
- **THEN** os cartões mantêm ausência/desatualização, sem simular métricas ou saúde
