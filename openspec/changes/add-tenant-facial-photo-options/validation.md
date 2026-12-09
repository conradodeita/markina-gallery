# Validação local — interruptores de referência facial

## Escopo e autorização

Em 09/12/2026 o proprietário confirmou o desenho e autorizou prosseguir, com preservação expressa das buscas em funcionamento. A implementação limita-se às preferências por tenant, à apresentação das ações e à admissão de novas referências. Motor, workers, indexação, comparação, ranking, retenção, clique em região e consultas existentes permanecem nos caminhos atuais. Nenhuma operação em produção está autorizada por esta implementação.

Worktree: `codex/tenant-facial-photo-options`, base `a663605a` (origin/main reconsultada por fetch em 09/12). Recursos sintéticos locais próprios: container `pyp-facial-switches-pg-20261209`, rede `pyp-facial-switches-20261209`, PostgreSQL 17.11, armazenamento temporário e porta `127.0.0.1:15470`; os três containers Evolution preexistentes foram preservados.

## 1.1 Expansão de schema

- `python -m pytest tests/test_tenant_facial_photo_migration.py -q --tb=short -p no:cacheprovider`: **1 passed** (24,84 s), PostgreSQL descartável. Upgrade real 0135 → 0136, snapshot das tabelas/colunas anteriores preservado, contas existentes e novas com ambos os campos verdadeiros, inserção SQL com colunas antigas e defaults ORM válidos; gate corrente reconhece a head.
- Preparação inicial do ensaio recusou corretamente a migration histórica de créditos por faltar proprietário sintético. Corrigida apenas a fixture, reutilizando o seed de proprietário existente, sem alterar migrations históricas.
- `test_schema_revision_check.py` e `test_global_postgresql_backup_release_migration.py`: **20 passed, 1 skipped** na execução inicial; skip exclusivo do ensaio de porta 15471 não provisionado. Gate corrente atualizado para 0136; asserts históricos de 0133/0134/0135 preservados.

## 1.2 Preferências administrativas

- `python -m pytest tests/test_tenant_facial_photo_options.py -q --tb=short -p no:cacheprovider`: **5 passed** (18,57 s), PostgreSQL sintético e cookies reais. Matriz de preferências, persistência, duas contas, cliente/visitante/vínculo administrativo inativo recusados, payload estrito e auditoria sem dados pessoais.
- Dependência Mercado Pago ausente no venv compartilhado foi disponibilizada em diretório externo de teste na versão 3.6.0 pinada pelo repositório. Nenhuma dependência/configuração operacional foi alterada.

## 2.1 Admissão de novas referências

- `test_tenant_facial_photo_options.py`: **23 passed** (81,58 s) em PostgreSQL. As 16 combinações de preferências e canal (biblioteca, câmera, ausente, inválido) usam admissão real; recusa precede leitura do corpo, criação de consulta e filas e persistência de referência. Cliente legado sem canal continua aceito quando ambos os controles estão ligados. Alteração por outra conexão durante o upload é revalidada no lock, mantendo a consulta anterior. Consentimento ausente continua recusado.
- `test_login_photo_release_migration.py`: **4 passed**. O executor histórico 0135 continua recusando a head nova. Seu ensaio original usa cópia explícita da cadeia até 0135; nenhum contrato ou executor histórico foi afrouxado.

## 2.2 Preservação das buscas em execução

- Regressões adicionais: **5 passed** (26,08 s), cobrindo clique em região em todas as combinações e upload já admitido concluído depois de salvar ambos desligados. Worker real existente, provider externo sintético, índice cifrado sintético e PostgreSQL; resultado `ready` com duas candidatas e retomada pela API `latest`. A correção inicial do ensaio foi fornecer ao worker sua chave sintética obrigatória; nenhuma alteração no worker.
- Isolamento de disponibilidade estrangeira e revogação de vínculo: **1 passed** na execução anterior (23 casos anteriores desmarcados).

## 3.1 Configurações

- `npm test -- app/admin/settings/features-panel.test.tsx app/admin/settings/page.test.tsx`: **21 passed** (9,90 s). Defaults recebidos da API, opções independentes, reabertura, navegação por âncora, teclado e falhas de leitura/gravação com nova tentativa. Estilos e componentes existentes reutilizados.
- `npm ci --no-audit --no-fund`: dependências do lock instaladas exclusivamente nesta worktree, após identificar versões antigas no checkout compartilhado. Nenhum package/lock foi alterado.

## 3.2 Opções do cliente

- `npm test -- app/public-galleries/facial-photo-options.test.tsx app/facial-search-client.test.ts app/public-galleries/facial-search-panel.test.tsx`: **42 passed** (5,02 s), incluindo 32 regressões existentes. Matriz de botões/seletor, frase exata, captura guiada existente, header do canal selecionado, indisponibilidade só câmera sem seletor alternativo, arquivo descartado após mudança e recusa que atualiza preferências sem invalidar sessão/resultado. Consultas em fila e prontas mantêm a retomada quando ambos ficam desligados.

## 4.1 Fechamento local

### Ambiente e backend

- A execução final usa Python 3.12, PostgreSQL 17.11 descartável, FastAPI **0.165.1**, Pillow **13.0.0**, OpenTelemetry API **1.44.0** e Mercado Pago **3.6.0**, conforme os pins do repositório. Dependências complementares estão em diretório externo de teste, sem modificar o venv compartilhado ou os manifests.
- `python -m pytest tests/test_tenant_facial_photo_options.py tests/test_tenant_facial_photo_migration.py tests/test_login_photo_release_migration.py tests/test_schema_revision_check.py tests/test_global_postgresql_backup_release_migration.py tests/test_facial_integration.py -q --tb=short -p no:cacheprovider --junitxml=<diretório externo>/backend-pinned.xml`: **55 passed, 1 skipped**, 166,87 s. O único skip é o ensaio opcional de schema gate em porta 15471, não provisionada. O gate corrente e a expansão de 0135 são cobertos pelo PostgreSQL em 15470.
- Regressão ampliada `test_facial_search_worker.py`, `test_facial_integration.py`, `test_facial_comparison_guards.py` e `test_migration_downgrade_lock_guards.py`: **30 passed**, 541,09 s, no venv compartilhado anterior (FastAPI 0.141.1/Pillow 12.3.0), evidência complementar de compatibilidade. Não substitui a execução com pins acima; os novos cenários também executam o worker existente com pins e índices cifrados sintéticos.
- Ruff de todos os arquivos Python alterados: aprovado, sem erros.

### Frontend

- Suíte focada de sete arquivos (`features-panel`, página de configurações, cliente HTTP facial, opções de foto, painel facial, galeria pública e visualizador de regiões): **104 passed**, 17,97 s.
- Revisão identificou que a atualização depois de recusa por preferência precisava reutilizar o ciclo existente de contexto/autenticação, em vez de consultar a disponibilidade por um caminho paralelo. Teste de regressão reproduziu a falha antes da correção. Após reutilizar esse ciclo, os três arquivos afetados (`facial-photo-options`, `facial-search-panel`, `public-gallery`) passaram: **70 passed**, 8,40 s. As demais evidências continuam válidas, totalizando **105 casos distintos**. Nenhum algoritmo de busca ou polling foi substituído.
- `npm run lint`: zero erros, 32 avisos no projeto (incluindo dependências dos hooks do painel compartilhado). Esses avisos não são tratados como erro pelo lint. Não foi feita refatoração do lifecycle facial para silenciá-los.
- `npm run build`: aprovado em Next.js 16.4.5 após a última alteração, compilação em 1,75 s e TypeScript em 20,9 s; 26 páginas geradas. `npx tsc --noEmit` posterior: aprovado. O arquivo `next-env.d.ts` voltou ao conteúdo versionado após o build.

### Conferência visual e funcional

- `PLAYWRIGHT_MODULE=<módulo externo> FACIAL_OPTIONS_QA_OUTPUT=<diretório externo>/visual node scripts/tenant-facial-photo-options-visual-qa.cjs`: aprovado em Edge headless, **390 e 1280 px**, após a última alteração. O servidor de desenvolvimento foi vinculado somente a `127.0.0.1:3049`, com todas as APIs interceptadas e respostas sintéticas, incluindo a sessão. Não utiliza autenticação real, mídia, canais ou dados biométricos reais.
- Verificados âncora da seção, edição por teclado, gravação, persistência após recarga, quatro combinações na galeria e ausência de overflow horizontal e erros de página. Capturas `settings-390.png`, `gallery-face-only-390.png` e `dialog-390-01.png` inspecionadas visualmente; resultados e capturas ficam fora do Git em `C:/codex-data/test-runs/tenant-facial-switches-20261209/visual`.

### Revisão e limites operacionais

- `openspec validate add-tenant-facial-photo-options --strict`: aprovado. `openspec instructions apply`: `all_done`, **7/7 tasks**. `git diff --check`: sem erros. O lint do painel na base também retornou dois avisos de dependências de hooks; a execução corrente preserva essa quantidade, incluindo a atualização das preferências.

- Diff funcional revisado: dois campos/defaults no tenant, migration aditiva 0136, API administrativa e guarda de novas referências, botões/seletores e orientação do cliente. Não há alterações em `backend/app/facial/`, no visualizador de regiões, workers, indexação, comparação, ranking, retenção ou configurações de capacidade. Nenhuma limpeza de código independente foi elegível; rotas, câmera, consentimento e recuperação existentes foram reutilizados.
- Foram atualizadas apenas as verificações da head corrente. As migrations e os executores protegidos históricos mantêm seus hashes, revisões e recusas de incompatibilidade. A publicação antiga de 0135 não pode ser reutilizada para aplicar 0136.
- O servidor de desenvolvimento foi encerrado. Após verificar os IDs e a propriedade dos recursos, o container e a rede sintéticos foram removidos. As portas 15470/3049 ficaram sem listener e os três containers Evolution preexistentes permaneceram em execução. Nenhum prune, recurso de terceiros ou operação em produção.
- A implementação local não mede locks, duração da expansão, compatibilidade do corte ou disponibilidade de produção. Publicação exige inventário atual, revisão do schema 0136 e autorização operacional específica, preservando workers faciais e RawTherapee. No fechamento da implementação local ainda não havia commit de implementação, push, merge, deploy, migration de produção, sincronização de spec consolidada ou arquivamento.

## Continuação para revisão e integração — 09/12/2026

- Após o pedido do proprietário para prosseguir, a preparação passou a incluir commit restrito à change, push da branch de trabalho e PR em rascunho. A autorização permanente de commit/push está registrada no `AGENTS.md`; não inclui merge ou publicação.
- `git fetch origin main`: `a663605ad14ad1aff0198d8f37e3e991fd4cc22f`, sem mudança da base validada. Fontes, dependências fixadas e configuração da implementação permanecem iguais às evidências acima; não repetir testes longos sem nova premissa ou falha.
- `python scripts/ci_local.py --base origin/main`: aprovado, incluindo os contratos rápidos de CI, Ruff dos módulos alterados e do backend inteiro, lint do frontend (zero erros, 32 avisos) e OpenSpec estrito. O gate informa que suíte integral, builds de imagem e Gitleaks continuam obrigatórios no GitHub Actions.
- Leitura pública de `/api/health`: `status=ok`, `service=web`; esse endpoint não prova versão da API, estado das filas ou disponibilidade de cada worker. Nenhum acesso de cliente ou ação biométrica foi executado.
- O canal protegido facial continua tendo como última publicação listada a execução `48330555199`, concluída com sucesso em 09/12/2026 às 12h03 BRT. Seu recibo versionado em `stabilize-indexed-region-search-concurrency/publication.md` registra produto `6c38d9180dd61b6252b735d2108eabac1f75132c` e schema `20261207_0135`. Isso é evidência da publicação anterior, não um inventário novo do host. Não foi acionado o workflow de inventário, que também exige revisão humana do ambiente production.
- A etapa de revisão não aciona os publicadores históricos 0135, não aplica 0136, não troca API/web ou consumidores e não modifica configuração, capacidade, modelos, filas, dados ou recursos de terceiros. CI pendente será reportada sem polling contínuo, conforme a preferência do proprietário.
