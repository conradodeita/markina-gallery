## ADDED Requirements

### Requirement: Recuperação de falha transitória sem perda de isolamento

O consumidor SHALL sobreviver a erro transitório de banco seguido de lease expirado, cancelado ou substituído. MUST preservar o claim vigente, o orçamento de tentativas, a retomada durável e a higienização existente, sem publicar candidatas pelo claim inválido nem impedir o atendimento de outras clientes.

#### Scenario: Erro de banco seguido de lease inválido
- **WHEN** uma consulta enfrenta erro transitório e seu claim deixa de ser válido antes do registro da falha
- **THEN** o consumidor abandona somente aquele claim e continua disponível para o próximo job
- **AND** não sobrescreve lease novo, cancelamento ou resultado de outra execução

#### Scenario: Expiração concorrente com processamento
- **WHEN** a rotina de retenção vence uma consulta enquanto o consumidor grava progresso ou finalização
- **THEN** as transações não mantêm uma ordem circular de locks, e cancelamento/exclusão continuam idempotentes
- **AND** nenhum resultado é publicado após a revogação aplicável

#### Scenario: Expiração de região mantém o contrato de autorização
- **WHEN** uma consulta por região expira enquanto ainda está em processamento
- **THEN** a referência de região é removida junto com a transição terminal, sem estado intermediário inválido no banco
- **AND** o constraint de autorização direta permanece aplicado

### Requirement: Trabalho de autorização proporcional ao acervo

A busca SHALL preservar autorização, vínculo, política, rollout, índice e fingerprint no processamento e na publicação, sem multiplicar desnecessariamente consultas ao banco por rosto da mesma foto. O volume de trabalho MUST permanecer limitado por páginas/lotes e não compartilhar autorização entre clientes ou tenants.

#### Scenario: Várias faces na mesma fotografia
- **WHEN** o índice autorizado contém várias faces da mesma foto
- **THEN** os cálculos preservam correspondências e classificação existentes, com consultas limitadas ao trabalho necessário sobre o snapshot e as fotos
- **AND** revogação, cancelamento ou substituição da foto durante a execução impedem publicação indevida

#### Scenario: Volume realista com guardas reais
- **WHEN** a validação sintética processa milhares de fotos e rostos com os controles de autorização do worker habilitados
- **THEN** mede consultas e duração do caminho completo, e verifica equivalência de resultados com a fixture e isolamento entre clientes
- **AND** testes que omitem esses guardas não servem como prova de desempenho do worker completo
