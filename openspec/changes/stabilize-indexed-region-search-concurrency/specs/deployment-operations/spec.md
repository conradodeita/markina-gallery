## ADDED Requirements

### Requirement: Publicação facial limitada ao runtime inventariado em 0135

A publicação SHALL vincular SHA, CI aprovada, revisão humana e fingerprint ao inventário atual de API e consumidores faciais. MUST preservar schema 0135, configuração, modelos, dependências, filas e serviços externos à troca, incluindo RawTherapee. Candidatos alteram somente os módulos revisados sobre as imagens exatas existentes.

#### Scenario: Preparação não altera serviços ativos
- **WHEN** a operação protegida prepara os candidatos
- **THEN** comprova camadas/configuração, módulos e assets preservados em contêineres isolados sem rede ou credenciais
- **AND** não troca nem para serviços ativos

#### Scenario: Publicação após drenagem
- **WHEN** o inventário aprovado continua válido e não existem buscas/jobs faciais ativos
- **THEN** a execução MUST criar e validar os quatro candidatos parados com nomes temporários antes de interromper admissões pela pausa da API
- **AND** encerra cooperativamente os consumidores alvo e revalida a drenagem antes da troca
- **AND** timeout, drift ou processo não encerrado bloqueia a sequência sem SIGKILL

#### Scenario: Configuração do candidato diverge antes da pausa
- **WHEN** Docker devolve configuração ou identidade diferente da prevista para um candidato
- **THEN** a publicação SHALL bloquear antes da parada e registrar a identidade do candidato sob o fingerprint da operação
- **AND** somente `null` e `false` de `HostConfig.OomKillDisable` são equivalentes entre representações observadas do mesmo padrão

#### Scenario: Originais e recuperação
- **WHEN** a publicação conclui ou falha após produzir efeitos
- **THEN** os originais permanecem retidos e o journal identifica os efeitos e a operação de recuperação aprovada
- **AND** saúde, HTTP, schema e serviços preservados são verificados antes de declarar sucesso

#### Scenario: Originais já restaurados
- **WHEN** a restauração anterior já deixou os originais saudáveis com nomes e configuração aprovados e os candidatos abandonados parados ou ausentes
- **THEN** a recuperação protegida SHALL confirmar esse estado sob fingerprint próprio e registrar a verificação no journal sem reiniciar serviços nem recarregar o proxy
