# Evidências e continuidade

## Observação real em 08/12/2026

Consultas somente leitura por SSH, PostgreSQL em transações READ ONLY com timeout e saídas técnicas sem dados pessoais, mídia, vetores ou chaves. Galeria indicada pelo proprietário: Encerramento 2026. Nenhuma alteração no servidor, configuração ou acervo durante o acompanhamento.

- Política facial ativa. Agregador oficial do índice: 4968 fotos, 4966 prontas, duas sem índice, zero jobs de indexação falhos ou em processamento; 31053 faces detectadas. O snapshot das buscas acompanhadas contém 4966 fotos.
- No recorte iniciado às 22:34:50 BRT, a amostra das 23:40:52 separou uma busca por região pronta em 1289,9 s; uploads com dois resultados (média 613,2 s), três expirados (média 908,8 s), dois cancelados e um em execução. Cancelamento não é necessariamente erro: outra tentativa pode cancelar a anterior.
- A consulta acompanhada por pedido explícito iniciou às 23:35:28 e concluiu às 23:45:28, status ready, 4966 comparações e 238 candidatas ainda válidas na checagem das 23:45:50. Job completed, uma tentativa, sem categoria de erro. A monitoração dessa consulta foi encerrada após seu terminal.
- Durante o início do acompanhamento, o worker de busca passou de dois para três reinícios. Logs registraram DeadlockDetected/OperationalError e depois FacialJobError de lease inválido às 23:33:10 e 23:34:27. Último start 23:34:28; healthy, OOMKilled=false, sem novo reinício durante a consulta acompanhada. Limites existentes de search: 0,75 CPU e 512 MiB, diferentes dos limites de RawTherapee.
- API da galeria nos últimos 20 minutos da amostra: POST de admissão com 202, 422, 429 e 503; GET de progresso/resultados com 200 e 404. Logs de acesso compartilham a rota entre upload/região, portanto não permitem atribuir a origem das recusas isoladamente. Nenhum payload de cliente foi coletado para tentar fazê-lo.

## Hipóteses locais a reproduzir

- Erro inesperado seguido de lease inválido durante repository.fail pode escapar do handler; lease inválido direto já tem cobertura e não deve ser confundido com a lacuna.
- Worker e limpeza de expiração aparentam obter locks de request/job em ordens opostas. A causa exata do deadlock real exige reprodução controlada; não presumir que qualquer cliente concorrente produziu aquele conflito.
- Engine invoca autorização para cada embedding, repetindo controles de foto/cliente e leituras de banco. A fixture de volume existente pula esse callback, e o ensaio de 100 admissões termina com no_face; nenhum deles comprova o caminho real de clique concorrente sobre milhares de faces.

## Validação local

Em andamento. Registrar comandos, ambiente, falha antes da correção, resultados depois, medições, revisão do diff e limites antes de concluir as tarefas.

### Task 1.1 — recuperação de erro secundário de lease

Regressão `tests/test_facial_worker_failure_recovery.py`, dados sintéticos SQLite em diretório temporário exclusivo. Duas clientes da mesma galeria iniciam buscas por região; o teste executa `face_worker.main("search")`, o loop bloqueante, claims e handlers reais. A fronteira de comparação injeta `OperationalError` após rollback e uma sessão independente confirma expiração, novo claim ou cancelamento. Modelos/Redis/notificação são fronteiras simuladas; o repositório e a persistência dos estados/candidatas não são mockados.

- Antes da alteração funcional, `python -m pytest tests/test_facial_worker_failure_recovery.py -q --tb=short --basetemp C:/codex-data/tmp/facial-task11-before-final-20261208`: **3 failed em 61,50 s**. Nos três cenários o tratamento da falha inesperada levantou `FacialJobError` de lease em `repository.fail`; o handler externo repetiu a mesma operação e a exceção encerrou o loop antes do atendimento da segunda cliente.
- Depois da correção, mesmo arquivo, basetemp exclusivo `facial-task11-after-20261208`: **3 passed em 61,67 s**. A segunda cliente termina ready/completed e recebe somente a candidata sintética esperada. Claim substituído ou cancelado preserva estado, token, validade, tentativas e categoria de erro. Claim expirado é retomado com duas tentativas, sem resetar orçamento, e conclui normalmente.
- Correção limitada a `jobs.py`, `search_worker.py` e `face_worker.py`: `FacialLeaseLost` especializa o erro já existente; `recover_failure` faz rollback e reutiliza `fail` estrito, capturando somente perda de lease. Nesse caso abandona a execução sem reabrir/cancelar jobs nem escrever resultado. O chamador de busca registra outcome negativo, e o consumidor continua. Nenhum `except Exception` novo foi adicionado; erro persistente distinto da perda de claim não é silenciosamente ignorado.
- Ruff direcionado e `git diff --check` passaram. OpenSpec strict passou. O processo de regressões existentes (`tests/test_facial_jobs.py tests/test_facial_runtime.py tests/test_facial_worker_entrypoint.py tests/test_facial_search_latency.py tests/test_facial_search_worker.py -q -k 'not one_hundred and not index_volume'`) atravessou sem falhas os 19 casos iniciais de jobs/runtime/entrypoint/latência, incluindo interrupção por cancelamento e lease expirado durante decrypt. A execução mais ampla continua como checkpoint de integração, sem iniciar duplicata nem atribuir a ela sucesso consolidado antes do término.
- Revisão proporcional: o wrapper reúne apenas a recuperação repetida nos três handlers afetados, preserva `fail` e a compatibilidade com catches de `FacialJobError`. Não houve remoção de código sem consumidor comprovado, alteração de engine, retenção, recursos, configuração ou produção.

A injeção reproduz a fronteira de erro e a perda de claim; não comprova uma disputa real de locks SQLite. Essa parte pertence à reprodução PostgreSQL da task 1.2. As medições desta seção não constituem ensaio de carga nem SLO de produção.

### Reprodução inicial de busca e retenção em PostgreSQL

Banco efêmero sintético local exclusivo, PostgreSQL 17-alpine, loopback 15470, schema UUID próprio por execução, duas sessões e barreiras nos pontos de acesso aos jobs. Nenhuma conexão de produção usada.

- Probe de upload com o progresso real do repositório e a rotina real de cleanup reproduziu `OperationalError`/`DeadlockDetected`: busca mantém lock do search job e tenta alterar request; limpeza altera request antes de tentar cancelar search job. A expectativa de ambas as operações concluírem sem erro falhou. Isso comprova essa inversão no código local, sem afirmar que identifica todos os deadlocks históricos de produção.
- Probe inicial por região encontrou antes `IntegrityError`/`CheckViolation`: a limpeza remove a região da referência e uma consulta intermediária provoca autoflush antes da transição do estado para terminal. O contrato de autorização direta não permite região nula enquanto a consulta permanece searching. A correção da task 1.2 deve preservar esse contrato e tornar a transição de expiração atômica, em vez de afrouxar o constraint.
- Os probes iniciais ficaram fora do Git; serão convertidos em regressões permanentes proporcionais ao contrato ao implementar a task 1.2.

### Task 1.2 — lock e expiração atômica validados

Regressão permanente `tests/test_facial_retention_concurrency.py` usa duas sessões PostgreSQL reais com domain guard e barreiras, upload e indexed_region, mantendo o contrato de autorização direta. BEFORE: 2 failed/31,93 s, por deadlock e violação de constraint. AFTER: 2 passed/27,45 s; repetição após simplificar a coleta de erros do teste: 2 passed/19,71 s. `tests/test_facial_search_worker.py -k 'cleanup or retention or expired'`: 2 passed, 20 deselected/30,20 s. Ruff e diff aprovados.

A retenção obtém locks dos jobs de busca pendentes antes de alterar a request e apura o snapshot pendente antes de remover a região/transicionar para terminal. O teste verifica progresso concorrente concluído, request expirada, referência removida, job search cancelado e cleanup concluído. O constraint não foi relaxado. Os registros sintéticos ficam em schema próprio removido pela fixture. Isso valida a fronteira search/progresso versus cleanup demonstrada, não todos os possíveis conflitos de banco da aplicação.

Ampliação da mesma regressão para finalização real do job concorrente com cleanup: quatro combinações upload/região × progresso/conclusão, **4 passed em 28,68 s**. Na conclusão, request e job permanecem ready/completed e a limpeza remove somente a referência vencida; no progresso, request/job expiram/cancelam como previsto. Ruff dos quatro módulos alterados e dos dois arquivos de regressão, e diff check, passaram.

### Baseline do caminho completo de clique

Fixture sintética SQLite com 20 fotos, criptografia e referência por região, guardas reais de execução/publicação e `enable_domain_guard` usado pelo loop de produção. Sem fornecedor biométrico externo nem dados reais. Contagem cobre o processamento e a publicação, excluindo admissão/claim e preparação da fixture.

| Fotos | Faces | Comandos SQL | SELECTs | Duração local |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 20 | 503 | 485 | 1,2312 s |
| 20 | 80 | 1463 | 1445 | 3,2959 s e 2,4317 s em duas clientes sequenciais |
| 20 | 160 | 2744 | 2726 | 3,9720 s |

Todas terminaram ready, com 20 comparações e 20 candidatas corretas e isoladas. Cada rosto adicional acrescentou 16 comandos SQL; a passagem de 80 para 160 faces acrescentou também uma leitura de página. A medição anterior sem o hook de domínio teve 22 comandos a menos por consulta e não é o baseline completo. São medições locais pequenas, não validação de SLO para 100 clientes, PostgreSQL ou ARM.

### Task 2.1 — comparação consolidada em validação

Escolha implementada: nenhuma memorização/TTL de autorização. O callback lê um guarda SQL consolidado e bloqueia o job a cada rosto; engine e publicação mantêm seus guardas. Os predicados existentes de request e foto foram extraídos para reutilização. Rollout usa os mesmos campos do draft e estados; calibração de produção e representação legada mantêm validadores especializados.

`test_facial_comparison_guards.py`: fixture inicialmente tinha caminhos sintéticos de prévia repetidos, corrigidos para caminhos exclusivos antes de avaliar desempenho. Com o guarda anterior reproduzido em processo de teste por substituição da função de comparação (sem reverter arquivos), o teste de orçamento falhou: **2744 > 740**, 20 fotos/160 rostos. Com a correção: **504 SQL**, resultados iguais. Os quatro casos de orçamento/revogação (flush, DML e sessão externa entre rostos da mesma foto) passaram em 78,44 s.

Ampliação do orçamento: 20 fotos/160 rostos e 1000 fotos/3000 rostos, relógio monotônico de heartbeat fixado somente para contagem estável, prazo UTC do lease permanece real. **2 passed em 99,52 s**, respectivamente 504 SQL/3,065 s e 7186 SQL/53,123 s de processamento. Nenhum vetor/modelo real foi carregado; embeddings da fixture têm resultado conhecido e todas as fotos esperadas são verificadas. As regressões maiores de autorização e o teste PostgreSQL de concorrência ainda estão em execução; não declarar tasks 2.1/2.2 concluídas antes desses resultados.

Fechamento da task 2.1: `test_facial_search_latency.py test_direct_region_search.py test_face_region_search.py -k 'not index_volume'`: **38 passed, 1 deselected/417,36 s**, incluindo cancelamento/lease durante decrypt, índice invalidado e matrizes de revogação. O volume com guardas reais acima substitui a omissão do volume antigo neste checkpoint. Teste adicional de leitura fresca verifica política, rollout, tenant, cancelamento e lease sem cache.

### Task 2.2 — clique concorrente em PostgreSQL

`test_facial_region_concurrent_clients.py`: admissões em oito threads e processamento em quatro consumidores locais, sem modificar concorrência/configuração de produção. Duas contas, oito fotos com duas faces por galeria, 8 e 100 clientes. Uma request vence antes do processamento; as restantes precisam concluir com exatamente as fotos autorizadas da própria cliente e conta.

A tentativa inicial reutilizava fixture SQLite sem flush de dependências para PostgreSQL e falhou por FK; o setup foi corrigido com inserções ordenadas explícitas antes de avaliar o comportamento. Depois o cenário encontrou deadlock real de promoção de lock em tenant: inserts de candidatas obtinham KEY SHARE por FK antes do enfileiramento de cleanup tentar FOR UPDATE. Corrigido enfileirando cleanup antes de inserir candidatas, na mesma transação e sem alterar seus prazos. Não foi mudado modo de lock do fechamento, capacidade ou política de fila.

AFTER: **2 passed/112,74 s**. Oito clientes: 6,26 s total, processamento p50 1,75 s/p95 2,53 s. Cem clientes: 89,38 s total, processamento p50 2,39 s/p95 3,62 s; 99 ready e uma expired, sem contaminação de resultados. Duração total inclui admissão e processamento; throughput observado aproximadamente 1,12 consultas/s. O ensaio não simula 100 workers nem usa 100 galerias grandes: comprova isolamento e recuperação com concorrência limitada, não SLO ARM/produção.

### Checkpoint de integração final

O teste adicional `test_comparison_guard_reads_policy_owner_rollout_and_lease_fresh` passou (1 passed, 5 deselected/14,69 s), verificando política, geração do índice, rollout, versões, suspensão do tenant, cancelamento e troca de token de claim entre leituras. A checagem usa savepoints/flush e não permite reutilizar autorização anterior.

Ruff direcionado dos cinco módulos e quatro novos arquivos de testes, compilação dos módulos, OpenSpec strict e `git diff --check` passaram. Frontend, migrations, modelos/pesos, dependências, configuração/recursos Docker e credenciais não foram alterados. A revisão limitou a manutenção à extração dos predicados de request/foto e recuperação repetida; os guardas finais, engine, thresholds, retenção e backpressure permanecem aplicados.

Suite final em execução: `python -m pytest tests/test_facial_worker_failure_recovery.py tests/test_facial_retention_concurrency.py tests/test_facial_jobs.py tests/test_facial_runtime.py tests/test_facial_worker_entrypoint.py tests/test_facial_rollout.py tests/test_facial_search_worker.py -q --tb=short`, com PostgreSQL sintético explícito para os testes que o exigem e basetemp próprio. Atualizar com o resultado consolidado antes de marcar a task 3.1.

Resultado consolidado em 09/12/2026: **63 passed em 566,16 s**, exit 0. Depois da leitura final do diff, o guarda consolidado passou a exigir explicitamente kind=search e o mesmo client_id/parent_gallery_id da request; não mudou número de consultas ou algoritmo. Revalidação afetada: `test_facial_region_concurrent_clients.py test_facial_comparison_guards.py -k 'not bounded'`: **6 passed, 2 deselected em 193,83 s**, incluindo 100 clientes PostgreSQL e revogação entre rostos. Repetição do ensaio: 8 clientes/8,33 s total, p50 2,17 s/p95 4,03 s; 100 clientes/94,67 s total, p50 2,54 s/p95 3,07 s. Os dois volumes anteriores permanecem evidência de orçamento/resultado porque essa última mudança só estreita os predicados de identidade, sem novas leituras ou alteração do processamento.

## Fechamento local e limites

No checkpoint local inicial, cinco tarefas estavam concluídas e validadas, com diff limitado a cinco módulos faciais, quatro arquivos novos de testes e os artefatos desta change. Não há alteração de frontend, migration, dependência, modelo ou credencial. A correção foi depois commitada em `6c38d918` e enviada à branch `codex/fix-facial-search-concurrent-clients`, PR draft #536; checkout dedicado anexado ao chat, base `c72f40ec`. A preparação operacional posterior e suas validações constam de `publication.md`.

A produção segue sem receber esta correção. Não foi retomado acompanhamento de clientes, lote pendente ou ajuste de capacidade. O PostgreSQL temporário de desenvolvimento, contêiner exclusivo `pyp-facial-concurrency-test-20261208` com dados sintéticos em tmpfs, teve identidade/label verificados e foi parado após os checks finais, exit 0. Sua remoção automática não toca serviços de outros projetos. Revisão humana, sincronização/arquivamento, integração e eventual publicação continuam etapas separadas, respeitando as autorizações aplicáveis.
