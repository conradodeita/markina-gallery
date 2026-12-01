# Validação do porte — 01/12/2026

## Escopo e proveniência

- Worktree isolada `D:/pyp-hotfix-reconciliation-20261201`, branch `codex/reconcile-production-hotfixes-20261201`, base `39c32662c10211afc3692c1e718a1531a8ea44eb`.
- A base passou no CI #1593, run `46699930917`. Esse resultado não valida o diff desta candidata.
- Upload: fontes preservadas em `C:/codex-data/worktrees/hotfix-upload-owner-20261130`, commits funcionais `0813dd4e`, `6722d311`, `6a98eb74`, `e93c1bb4`. Os patchers antigos foram lidos como evidência: os quatro gates de admissão e a ordem galeria→pasta não estavam integralmente nos arquivos normais da API da fonte. Foram portados semanticamente, sem executar patchers nem usar imagens antigas.
- Financeiro: delta funcional de `e93c1bb4..6a4907a1` da worktree `C:/codex-data/worktrees/hotfix-sales-financial-filters-20261201`, somente API, interface e regressões financeiras. Não incorporar a branch inteira, cuja base é antiga.
- As duas changes originais foram copiadas como documentação histórica, preservando seus gates reais e pendências. Não são recibos de publicação desta candidata. Nenhum operador, Dockerfile de hotfix, snapshot de imagem ou patcher operacional foi incluído.

## Contratos revisados

- Admissão mantém proteção de Tenant/encerramento; NO KEY UPDATE é opt-in, default financeiro continua FOR UPDATE. Processamento bloqueia conta antes de galeria/pasta. Cadastro e segunda transação do source bloqueiam galeria antes de pasta e revalidam vínculo; arquivo/recuperação e galeria ativa continuam barrando escrita.
- Feedback conta somente uploadJpeg resolvido, continua após erro individual e distingue envio sem confirmação de fechamento pendente. Não reenvia nem recupera fotos históricas.
- Seleções abertas excluem pedidos; provedor/meio excluem seleções. Listagem e CSV compartilham filtros e isolamento; interface limpa/desabilita meio ao escolher seleções.
- Proprietário finite: teste reaproveitado da frente `D:/pyp-owner-finite-credits`, ampliado para comprovar recusa com saldo zero. Concessão própria idempotente, reserva, débito e autoridade global preservados. O filtro visual unmetered não muda modo da carteira nem cria isenção por papel.
- A main base ainda contém política legada unmetered. A change `use-finite-owner-credits` continua dependência obrigatória do candidato comercial, sem conversão da carteira real nesta etapa. Trechos históricos de isenção no roadmap não substituem a decisão posterior do proprietário registrada no design desta change.
- Compose altera somente restart do worker para unless-stopped; preserva target backup-worker e shutdown de ajuste integrado. Nenhuma recriação de serviço executada.

## Evidência local na candidata

Ambiente Python: `C:/codex-data/venvs/pickyourpic-saas-74f613/Scripts/python.exe`. Cada processo de testes de banco usou URL SQLite sintética exclusiva em memória compartilhada, sem dados de clientes. Execuções iniciais que colidiram na fixture SQLite padrão foram interrompidas apenas nos processos próprios e substituídas por estas execuções isoladas; não contam como aprovação.

| Verificação | Resultado |
| --- | --- |
| `pytest -q backend/tests/test_upload_media_transaction.py` | 6 passaram; rollback preserva erro original, conta suspensa recusada, admissão e defaults de lock |
| `pytest -q backend/tests/test_photographer_credits.py -k 'cross_tenant_source or new_photo_registration or retained_source or interrupted_source'` | 2 passaram, 49 desmarcados; isolamento source e cadastro |
| `pytest -q backend/tests/test_photographer_credits.py -k finite_owner_uses_own_credits_without_losing_global_grant_authority` | 1 passou, 51 desmarcados; execução final inclui recusa por saldo zero |
| `pytest -q backend/tests/test_photographer_credits.py -k 'upload_route or upload_rechecks_archive_state or cover_upload or unmetered_content_upload'` | 6 passaram, 46 desmarcados em 96,77 s; revalidação após corpo, falha/rename/replay, identidade de conteúdo e capa |
| `pytest -q backend/tests/test_payment_filter_methods.py backend/tests/test_payment_status_visual_groups.py backend/tests/test_tenant_commerce.py` | 23 passaram em 234,49 s |
| `PYP_RUN_UPLOAD_LOCK_REGRESSION=1 pytest -q scripts/test_upload_lock_postgres.py` | 14 passaram em 20,46 s; PostgreSQL real sintético, sem rede/portas/volumes persistentes |
| `npm test -- --run app/admin/credits/credit-upload-status.test.tsx app/admin/galleries/gallery-editor.test.tsx app/admin/payments/redesign.test.tsx` | 85 passaram em três módulos; aviso jsdom de navegação sem falha |
| `npx tsc --noEmit --incremental false` | Sem erros |
| ESLint dos sete arquivos frontend afetados | Zero erros; 11 warnings existentes de parâmetros de teste e img |
| Ruff backend/app e backend/tests | Passou também após ampliação final do teste finite |
| OpenSpec strict das três changes | Passou após inclusão do cenário finite |
| Gitleaks 8.24.3 sobre diff staged, com redact | Sem segredos encontrados em aproximadamente 111,6 KB |
| `git diff --cached --check` | Passou após normalizar apenas linhas finais das duas tasks históricas recém-copiadas |

O ensaio PostgreSQL usa a imagem local fixada `sha256:ff87138949ad9a46f32ff23bd6852b52ce024a13dffe9b4087be98292cdd3b4f`, container de nome aleatório próprio, network none e PGDATA tmpfs. A limpeza fica restrita ao container criado pelo teste, verificando a imagem. Os cenários SQL comprovam compatibilidade dos locks/FKs, ciclos anteriores, encerramento e replay; não equivalem a um lote de fotos real passando pela API inteira.

## Build e gates pendentes

O node_modules da worktree é uma junction para outra worktree com package-lock idêntico. O build Turbopack recusou resolver dependências fora da raiz; a tentativa Webpack também falhou na resolução das fontes CSS nesse arranjo. Não se alterou configuração do produto para contornar o ambiente. Build em cópia isolada dos arquivos frontend versionados atuais em `D:/pyp-hotfix-build-20261201-r1`, com `npm ci --no-audit --no-fund` do mesmo lockfile e `npm run build`: passou, TypeScript sem erros e 27 páginas estáticas geradas. Todos os arquivos frontend versionados foram comparados por SHA-256 entre fonte e cópia, sem divergências.

Total dos conjuntos locais distintos: 137 testes aprovados (6 mídia + 2 cadastro/isolamento + 1 proprietário finite + 6 source + 23 financeiro + 14 PostgreSQL + 85 frontend). PR em rascunho publicada: https://github.com/conradodeita/markina-gallery/pull/469, commit funcional `d13cdab6495879cf799d7d2470769e4e5ff48bb9`, seguido somente deste registro documental. Conferir CI do HEAD exato da PR; primeira consulta aproximadamente 20 minutos após o último push, depois intervalos de cinco minutos, salvo informação nova do proprietário. Task 3.2 permanece aberta até esse gate passar. Merge exige autorização própria. Não houve deploy, migration, operação financeira, conversão de carteira ou escrita em produção.

## Primeiro CI da PR #469

No HEAD documental `d2cefa6a033d70748549f67ea33a647e9dbfad95`, run `46706663111`, a primeira consulta ocorreu após o intervalo combinado de 20 minutos. OpenSpec, Gitleaks, qualidade backend e imagens runtime AMD64/ARM64 passaram; frontend teve 759 testes aprovados e uma falha em `app/library/mercadopago-product.test.tsx`. Causa delimitada: a regressão de compatibilidade ainda buscava o label antigo `Provedor`, substituído pelo seletor aprovado `Provedor e meio de pagamento`. Corrigido somente o label no teste, preservando a seleção Mercado Pago agregada e suas expectativas financeiras/transacionais. Backend ainda em execução naquele momento; não presumir aprovação. A task 3.2 continua aberta até o CI da correção passar.

Reteste local do módulo afetado: três testes aprovados em 7,20 s. Nenhum arquivo funcional ou configuração mudou nessa correção; build/typecheck e os testes anteriores permanecem aplicáveis sob as mesmas premissas. Total local distinto passa a 140 testes aprovados.

Após mais de 50 minutos de suíte, shards backend 0/1 continuavam em execução, enquanto 2/3 tinham passado; a base verde concluiu todos em aproximadamente 14–19 minutos. A API de logs retornou 404 para o job ativo, impedindo localizar o último teste por esse canal. O envio da correção já validada substitui a execução anterior pela regra de concorrência existente; examinar os logs encerrados dessa execução para delimitar a demora, sem presumir sucesso, cancelar recursos de produção ou alterar timeouts/gates.

## Regressão PostgreSQL da suspensão durante render

Os logs encerrados mostram shard 0 sem nova linha de progresso após 77% e shard 1 após 79%; isso delimita a investigação, mas não identifica sozinho o último teste executado. A lista de coleta do artifact do shard 2 e o mesmo perfil/algoritmo de partição foram usados para localizar os módulos candidatos, sem executar novamente a suíte inteira.

No Docker Desktop local verificado (`desktop-linux`, Linux), PostgreSQL 17.11 foi criado exclusivamente para o ensaio, com imagem fixada, label própria, PGDATA tmpfs, senha sintética e porta loopback 15470 previamente conferida livre. A primeira instância própria com porta aleatória foi encerrada por ID/imagem/label verificados, pois a fixture existente exige 15470 e nome de banco sintético exato. Nenhum recurso de terceiro foi alterado. Somente esse PostgreSQL recebeu limites de statement 8 s/lock 1,5 s para diagnosticar espera; esses parâmetros não foram aplicados a runtime ou CI.

A regressão antiga `test_suspensao_durante_render_nao_publica_A_e_worker_avanca_B` falhou de forma controlada em 6,89 s com SQLSTATE 55P03: o callback síncrono de Image.save tentava confirmar uma segunda transação de suspensão enquanto generate_derivatives já mantinha o lock da conta. O teste aguardava a transação que ele próprio impedia de progredir. O conjunto acervo/mídia/encerramento teve 39 aprovações e somente essa falha, em 115,10 s.

Sem remover o lock ou mudar código de produto, a prova foi alinhada à serialização explicitada no design: conflito concorrente real com espera limitada e SQLSTATE conferido, suspensão após término e recusa de nova geração; caso separado garante suspensão confirmada antes da geração, ausência de derivados de A e progresso de B. Os dois cenários passaram em PostgreSQL; o módulo completo atualizado passou em seis testes, 26,53 s. Ruff, OpenSpec strict e diff-check passaram. Os demais módulos suspeitos continuam sob investigação dirigida; não presumir que esse achado explique sozinho ambos os shards.

O segundo bloqueio foi reproduzido em `test_tenant_domain.py::test_revogacao_durante_render_nao_publica_arquivo`, no callback de watermark, com o mesmo UPDATE concorrente síncrono e SQLSTATE 55P03. O conjunto de seis módulos suspeitos teve 47 aprovações e somente essa falha em 144,95 s. A prova foi ajustada para verificar o conflito durante watermark, término da transação admitida, suspensão confirmada e recusa posterior sem criar/substituir arquivos. O módulo completo atualizado passou em sete testes PostgreSQL em 19,71 s. A regressão de revalidação de commit e a de revogação após claim facial permanecem inalteradas e passaram.

Evidência complementar consolidada: 35 testes de acervo/encerramento, seis de mídia e 48 dos outros módulos suspeitos (incluindo os sete finais de domínio) aprovados, sem contar tentativas falhas nem repetições. Somados aos 140 anteriores, são 229 testes distintos com aprovação local aplicável ao código atual. As duas esperas foram delimitadas e reproduzidas em PostgreSQL; não foram resolvidas com skips, aumento de limites ou retirada de locks. A nova execução de CI deve confirmar o conjunto integrado.

O novo caso de suspensão confirmada passou também em SQLite (um teste, cinco desmarcados). O PostgreSQL próprio foi encerrado por ID/imagem/label verificados e sua ausência/porta liberada conferidas após o cleanup assíncrono do --rm; nenhuma instância compartilhada foi parada. Resultados de build e testes não afetados foram reutilizados porque só testes e documentação mudaram desde a implementação funcional.

## Gate final da PR — 01/12/2026, 16:19 BRT

- HEAD aprovado: `932554253ebde4f196e822c6d2730f2e24f118d0`.
- CI #1597, run https://github.com/conradodeita/markina-gallery/actions/runs/46720017969: completed/success. Primeira consulta após 20 minutos, segunda após cinco minutos; sem acompanhamento em tempo real.
- Quatro shards backend aprovados; frontend, backend-quality, runtime-images AMD64/ARM64, ci-scope, OpenSpec e Gitleaks aprovados. Jobs de release/produção não aplicáveis foram skipped; nenhum deploy foi executado.
- PR https://github.com/conradodeita/markina-gallery/pull/469 marcada pronta para revisão. Base main continua `39c32662c10211afc3692c1e718a1531a8ea44eb`; GitHub informa MERGEABLE/CLEAN.
- Resta task 3.3: autorização de merge desta PR e atualização da fila após a integração. A autorização anterior do porte local não foi tratada como autorização de merge/deploy.
- Este registro e a marcação de 3.2 são evidência documental posterior à CI, preservada localmente sem novo commit/push para manter o HEAD validado. Incorporar esse fechamento documental ao próximo passo autorizado. Nenhum outro arquivo local está alterado.

## Integração autorizada — 01/12/2026

O proprietário autorizou o merge. Imediatamente antes da operação, a PR permanecia OPEN/MERGEABLE/CLEAN, sem draft, HEAD exato `932554253ebde4f196e822c6d2730f2e24f118d0`, base `39c32662c10211afc3692c1e718a1531a8ea44eb` e checks aplicáveis aprovados. Merge via GitHub com match-head-commit, sem apagar branch: `64f58dd6d1f4644c6d44d6932a8b08ad22707f68`, mergedAt `2026-12-01T19:37:38Z`. O resultado MERGED foi consultado e origin/main atualizado por fetch, sem modificar outros checkouts.

As sete tasks desta change estão concluídas. Evidência de encerramento e fila de publicação seguem na próxima branch de continuidade B1; este registro não autoriza deploy, conversão de carteira, execução operacional ou arquivo/sync das changes originais. O CI da main após merge é execução separada e será consultado somente após o intervalo combinado, sem tratá-lo como já aprovado.

Revalidação pós-merge: run https://github.com/conradodeita/markina-gallery/actions/runs/46728460743 concluiu success no SHA main `64f58dd6d1f4644c6d44d6932a8b08ad22707f68`. Primeira consulta às 16:57 BRT, após 20 minutos do merge; segunda após cinco minutos, às 17:03 BRT, confirmou conclusão e nenhum job com falha. Esse CI valida a main integrada; não representa deploy ou autorização operacional B1. Fechamento documental preservado na branch de continuidade, sem reescrever o commit validado.

## Manutenção proporcional e limites

Removido apenas o lock tardio de conta substituído pelo lock inicial e as mensagens ilimitadas redundantes; testes de upload parcial foram ampliados por cenários em vez de duplicados. Defaults de outros consumidores foram preservados. Sem oportunidade segura para limpeza geral ou refactor financeiro/mídia adicional.

Não declarar erradicação de deadlocks ou lotes históricos integralmente concluídos. Gates de estabilidade/aceite das changes originais permanecem. A foto histórica receiving e diferença de contagens de lotes não foram alteradas nem investigadas novamente aqui. Validação visual autenticada em produção e conversão finita real não fazem parte deste porte local.
