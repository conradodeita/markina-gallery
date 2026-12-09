## ADDED Requirements

### Requirement: Publicação facial limitada ao runtime inventariado em 0135

A publicação SHALL vincular SHA, CI aprovada, revisão humana e fingerprint ao inventário atual de API e consumidores faciais. MUST preservar schema 0135, configuração, modelos, dependências, filas e serviços externos à troca, incluindo RawTherapee. Candidatos alteram somente os módulos revisados sobre as imagens exatas existentes.

#### Scenario: Preparação não altera serviços ativos
- **WHEN** a operação protegida prepara os candidatos
- **THEN** comprova camadas/configuração, módulos e assets preservados em contêineres isolados sem rede ou credenciais
- **AND** não troca nem para serviços ativos

#### Scenario: Publicação após drenagem
- **WHEN** o inventário aprovado continua válido e não existem buscas/jobs faciais ativos
- **THEN** a execução interrompe admissões pela pausa da API, encerra cooperativamente os consumidores alvo e revalida a drenagem antes da troca
- **AND** timeout, drift ou processo não encerrado bloqueia a sequência sem SIGKILL

#### Scenario: Originais e recuperação
- **WHEN** a publicação conclui ou falha após produzir efeitos
- **THEN** os originais permanecem retidos e o journal identifica os efeitos e a operação de recuperação aprovada
- **AND** saúde, HTTP, schema e serviços preservados são verificados antes de declarar sucesso
