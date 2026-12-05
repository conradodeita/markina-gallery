## ADDED Requirements

### Requirement: Armazenamento não bloqueia o painel operacional

A Visão Geral SHALL carregar seu resumo rápido independentemente da medição de bytes. Enquanto a medição estiver pendente, somente o card de armazenamento SHALL indicar cálculo; a tela MUST NOT aguardar esse resultado para mostrar indicadores, galerias e ações disponíveis.

#### Scenario: Medição demora após o resumo
- **WHEN** o resumo operacional responde e a medição continua pendente
- **THEN** a página apresenta seus dados e ações e mantém o card em “Calculando…” até receber a medição

#### Scenario: Medição falha
- **WHEN** a medição falha ou retorna indisponível
- **THEN** somente o card fica indisponível, preservando os demais dados; nenhum contador ou total parcial é inventado

### Requirement: Consulta de armazenamento própria e compatível

A API SHALL oferecer medição restrita ao tenant da sessão administrativa com resposta privada, sem aceitar tenant ou path arbitrários. O resumo completo antigo SHALL permanecer como padrão; a projeção rápida explícita MUST NOT iniciar coleta física. A medição SHALL reutilizar as autorizações, cache e prazo de frescor já existentes.

#### Scenario: Nova UI pede resumo rápido
- **WHEN** a sessão autorizada usa `include_storage=false`
- **THEN** o servidor responde as contagens e registros do tenant sem chamar a medição física

#### Scenario: Sessão consulta somente o armazenamento
- **WHEN** administrador autenticado consulta o endpoint próprio
- **THEN** recebe somente bytes/available do tenant autorizado com `private, no-store`; sessão ausente é recusada antes da medição

#### Scenario: Consumidor antigo
- **WHEN** um consumidor consulta o resumo sem a opção rápida
- **THEN** o comportamento completo de storage permanece compatível
