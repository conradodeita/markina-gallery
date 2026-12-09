## ADDED Requirements

### Requirement: Consulta por região isolada sob acessos concorrentes

Consultas iniciadas por clique em rosto SHALL manter origem própria, snapshot, progresso e resultado isolados por cliente e galeria sob acessos simultâneos. MUST preservar os guardas vigentes de região, índice, autorização, revogação, retenção, capacidade e rate limit, sem usar upload ou dados de outra cliente como fallback.

#### Scenario: Clientes diferentes usam rostos da mesma galeria
- **WHEN** clientes autenticadas e vinculadas iniciam consultas por regiões válidas da mesma galeria em uma janela concorrente
- **THEN** cada job aceito mantém seu progresso e suas candidatas sem cancelar ou substituir a consulta de outra cliente
- **AND** uma falha transitória ou expiração de uma consulta não encerra o consumidor das demais

#### Scenario: Revogação durante uma consulta por região
- **WHEN** o vínculo, a região, a foto ou a política de uma consulta deixa de ser válido antes da publicação
- **THEN** o sistema bloqueia a publicação daquele resultado e preserva as consultas independentes ainda autorizadas

#### Scenario: Distinção entre origens na validação
- **WHEN** uma regressão de concorrência ou desempenho é executada
- **THEN** a evidência identifica separadamente clique por região e upload, incluindo consultas recusadas ou expiradas quando observáveis
- **AND** sucesso de upload isolado não é usado como prova de sucesso de clique concorrente
