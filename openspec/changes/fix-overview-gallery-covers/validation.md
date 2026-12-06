# Validação local — capas da Visão geral

## Escopo e referência

- Data: 06/12/2026. Worktree `C:\codex-data\worktrees\hotfix-overview-covers-20261206\Photo Delivery`; branch `codex/hotfix-overview-covers-20261206`, criada de `d59ad96610cae503a5f6b9fc2ccca6ba903cdf71`.
- SSH limitado a inventário técnico e labels das imagens web/API: ambas identificam `d59ad966`; checkout remoto `492c141c` não representa as imagens publicadas. Não houve consulta a fotos/registros de clientes, escrita no servidor, deploy ou migration.
- Causa: `recent_galleries` não projeta capa; `frontend/app/admin/page.tsx` renderiza “Sem capa” incondicionalmente. A change `refresh-photographer-overview/tasks.md` também registra essa limitação do resumo anterior.
- Convivência: carteira finita e restore continuam no chat de origem. Há compartilhamento de arquivos de página/API; nenhuma entrega da carteira foi incorporada a esta branch. Integração e publicação precisam de decisão explícita.

## Ambiente sintético

- Dependências frontend instaladas por `npm ci --ignore-scripts --no-audit --no-fund`, sem alterar lockfile.
- Backend em venv dedicado fora do checkout, com `pip install -r requirements.txt`; banco SQLite exclusivo fora do checkout e `APP_ENV=test`. Nenhum `.env` ou configuração operacional alterada. A primeira coleta falhou por dependência Mercado Pago ausente no Python global; o ambiente dedicado foi alinhado ao requisito `mercadopago==3.6.0` antes de executar os testes.

## Regressões antes da correção

- Vitest `app/admin/page.test.tsx`: **2 falhas / 15 aprovados**; as duas falhas demonstram ausência da imagem em cards com URL de capa. O teste de compatibilidade com resumo sem campo já passa.
- Pytest dirigido (`overview_recent or admin_validation_summary_is_authorized`): falhas pela ausência de `cover_preview_url` na resposta. A fixture de derivado pendente usou inicialmente um estado inválido `processing`; foi corrigida para `queued`, conforme constraint do modelo. Essa falha de fixture não é evidência do bug.
- Entrega da miniatura: `admin_preview_prefers_small_thumbnail_and_preserves_default` falhou antes da correção porque a rota ignorava a escolha de tamanho e retornava a prévia de 1200 px da fixture.

## Resultados finais

- Projeção do resumo: `pytest tests/test_derived_galleries.py -k 'overview_recent or admin_validation_summary_is_authorized' -q --tb=short --disable-warnings -x` → **6 aprovados**, 114 não selecionados. Capa pronta, pendente (`queued`), ausente e arquivada; limite/ordem de cinco registros, filtro de excluídas e isolamento por tenant. O teste impede resolução de arquivos e geração durante o resumo.
- OpenSpec estrito e Ruff dos dois arquivos backend aprovados.
- Entrega administrativa: `pytest ... -k 'admin_preview_prefers_small_thumbnail or admin_thumbnail'` → **9 aprovados**, 120 não selecionados. JPEG sintético de 480×320 e bytes exatos, default preservado, headers privados, auditoria, fallback para miniatura inexistente/pendente/sem arquivo/caminho inválido/namespace alheio/capa retida de pasta fria; 404 quando faltam derivados e recusa de original; recusa de sessão anônima, cliente e foto de outro tenant.
- Para evitar a lentidão de DDL em SQLite no disco local, esses nove testes usaram SQLite em memória compartilhada, com conexão de retenção aberta somente durante o processo pytest. Mesmos modelos, constraints, fixtures, rotas e arquivos JPEG em diretório temporário; sem mocks de autorização nem resolução de mídia.
- Frontend: `npm test -- app/admin/page.test.tsx --reporter=dot` → **17 aprovados**. Usa o componente real `next/image`, verificando URL de mesma origem sem otimizador, lazy/async, carregamento e erro isolado, painel/carteira utilizáveis e somente as três consultas prévias. O JSDOM não aplica layout CSS: emite aviso de altura/posição de `fill` no evento de load sintético; a classe do pai define `position: relative` e altura reservada. Não é evidência visual em navegador.
- Backend integrado: **69 aprovados**, 114 não selecionados, 47,43 s. Executados `tests/test_derived_galleries.py` e `tests/test_media.py` com seleção `summary or cover or archived_folder_hides or admin_thumbnail or admin_preview_prefers or watermark or derivative`. Inclui regressões da projeção, autorização, capas e arquivo frio existentes, derivados e marca-d’água. Warnings de lifecycle FastAPI/DDL SQLite existentes nas suítes; nenhuma falha.
- Frontend integrado: `npm test -- app/admin/page.test.tsx app/admin/galleries/galleries.test.tsx app/admin/admin-navigation.test.tsx --reporter=dot` → **34 aprovados**, três arquivos. Avisos de `act` nos testes existentes da navegação e de layout do JSDOM, sem falhas.
- `npm run lint` → **exit 0**, zero erros e 33 avisos em arquivos fora do diff. `npm run build` → **exit 0**, compilação, TypeScript e geração de páginas concluídas.
- `npx eslint app/admin/page.tsx app/admin/page.test.tsx` → **exit 0**, sem avisos nos arquivos frontend alterados.
- `python -m ruff check backend/app/main.py backend/tests/test_derived_galleries.py`, `openspec validate fix-overview-gallery-covers --strict` e `git diff --check` aprovados. Diff revisado: somente esta correção e seus contratos/testes, sem configuração operacional, segredo, mídia real ou artefato de teste versionado.

### Reprodução backend em memória

Em `backend`, com as dependências de `requirements.txt` instaladas no ambiente de teste:

```powershell
$env:APP_ENV = 'test'
$env:DATABASE_URL = 'sqlite:///file:overview-cover-integration?mode=memory&cache=shared&uri=true'
python -c 'import sqlite3, pytest; keeper = sqlite3.connect("file:overview-cover-integration?mode=memory&cache=shared", uri=True); raise SystemExit(pytest.main(["tests/test_derived_galleries.py", "tests/test_media.py", "-k", "summary or cover or archived_folder_hides or admin_thumbnail or admin_preview_prefers or watermark or derivative", "-q", "--tb=short", "--disable-warnings"]))'
```

## Revisão e limites

- Manutenção proporcional: removido apenas o placeholder incondicional; reutilizados resolvedor de capa, rota administrativa, variantes de mídia, auditoria e headers. O pequeno componente local contém somente o estado da capa; não há novo pipeline nem código de carteira alterado.
- Testes de regressão derivam dos contratos da change e verificam respostas, bytes, dimensões, direitos de acesso e comportamento da UI, sem espelhar funções internas. O guard de geração/leitura é restrito ao contrato de não realizar I/O de imagens no resumo.
- Não foi medida latência com fotos reais nem feito aceite visual em navegador autenticado. O ganho de transferência é verificado com JPEGs sintéticos: prefere miniatura 480×320 menor que a prévia 1200×800 da fixture. Se faltar miniatura, a contingência pode transferir a prévia administrativa maior. Cache privado `no-store` preservado.
- A referência `3cb1b61a` informada na abertura não existe neste clone no momento da revisão; compatibilidade com a main atual e a entrega da carteira não foi presumida. Preservar a integração para decisão explícita e verificação do SHA candidato real.
- No checkpoint local inicial não havia push ou PR. Em toda a execução, nenhum merge na main, deploy, migration ou alteração de dados reais. Specs principais e arquivo da change aguardam revisão humana.

## Continuação — preparação da revisão

Após “Prossiga”, conferida a origem: main em `3cb1b61a6fd02abfb681379c461c88478f637293`, CI `47685161559` concluída com sucesso. A referência agora foi obtida por fetch; a limitação de disponibilidade local registrada acima é histórica. Entre produção e main, a mudança em `backend/app/main.py` acrescenta histórico à carteira em `admin_credit_wallet`, sem alterar o resumo ou a rota de prévia deste hotfix; `frontend/app/admin/page.tsx` não mudou. A branch continua baseada em `d59ad966`, com proposta de integração por PR. Carteira/restore, merge e operação de produção permanecem fora desta continuação.

- `python scripts/ci_local.py --base origin/main` aprovado: Ruff nos alterados e em todo o backend, ESLint sem erros e OpenSpec estrito com a versão fixada pelo script. Testes/builds completos e Gitleaks continuam gates de CI.
- Commit publicado: `8a65f1a1561aa106f2f6adc5e6b899dd76cf579c`, limitado aos cinco arquivos de código/testes e aos sete artefatos desta change. Worktree estava limpa após commit/push, antes destes recibos locais.
- `git merge-tree --write-tree --name-only origin/main HEAD` retornou sucesso sem conflitos, árvore `d8b572b900dd277b037dd2413823aa22270ba5af`.
- PR draft [#514](https://github.com/conradodeita/markina-gallery/pull/514), base `3cb1b61a`, head `8a65f1a1`; GitHub confirmou `MERGEABLE`. A branch está atrás da main porque preserva a base de produção; nenhuma branch protegida foi alterada. Commit de combinação usado pelo PR: `5bbfce79c11abee54a4d4ad5104431ad7370ae34`.
- CI [47689475444](https://github.com/conradodeita/markina-gallery/actions/runs/47689475444) **concluída com sucesso**, conferida após o retorno “CI verde” do proprietário. Head exato `8a65f1a1561aa106f2f6adc5e6b899dd76cf579c`; quatro shards backend, frontend, backend-quality, runtime-images ARM64/AMD64, OpenSpec, Gitleaks e agregadores aprovados. Jobs de produção ignorados por ser PR. PR segue aberto, draft, `MERGEABLE`, base `3cb1b61a`, sem revisões humanas registradas.
- Estes recibos finais de tasks/validation permanecem locais e não foram publicados em novo commit; o head remoto aprovado permanece `8a65f1a1`. Não foi iniciada nova CI nem executado merge/deploy ao registrar o resultado. Revisão humana e autorização específica de integração/publicação continuam pendentes.
