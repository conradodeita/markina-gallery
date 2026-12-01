# Validação e continuidade — 01/12/2026

## Autorização e isolamento

O proprietário solicitou distinção dos filtros e seleções abertas, perguntou pelo isolamento em produção e autorizou “Agora pode prosseguir”. A execução ficou em `C:/codex-data/worktrees/hotfix-sales-financial-filters-20261201`, branch `codex/hotfix-sales-financial-filters-20261201`, base e93c1bb4 do hotfix anterior. A worktree principal possui modificações preexistentes, inclusive em pagamentos; nenhuma foi copiada, revertida ou editada.

## Diagnóstico e regressões

- Consulta original inclui seleções somente com financial_status=None; o Literal rejeita open_selections com 422.
- Provedor Mercado Pago agregado inclui PIX e cartão. Os novos testes reproduziram dois erros de separação de meio e um 422 de seleção: 3 falhas/1 passado antes do patch backend.
- Quatro regressões de interface falharam antes do patch pela ausência dos controles/opções. Após o patch, o teste de limpeza encontrou dois botões existentes com mesmo rótulo; o teste foi ajustado para o botão dentro dos filtros, sem mudança de comportamento do produto.
- Backend: **18 testes passaram** em test_payment_filter_methods.py, test_payment_status_visual_groups.py e test_payment_operations_redesign.py. SQLite sintético em memória compartilhada; runtime local `C:/codex-data/venvs/pickyourpic-saas-74f613`. Nenhum banco real.
- Regressão A/B adicional em test_tenant_commerce.py: **1 passou**, verificando seleção por tenant, tentativa de cliente externo e combinação PIX/provedor/situação sem mistura.
- Frontend: primeira execução do diretório pagamentos teve 52 passados/1 falha no próprio teste de limpeza; repetição do arquivo alterado teve **11 passados**. Conjunto: **53 testes passaram**, com código funcional idêntico. ESLint e tsc --noEmit passaram.
- Ruff dos módulos/testes alterados, OpenSpec strict e git diff --check passaram. Cinco testes existentes do operador de preservação passaram.
- Uma tentativa de ampliar compatibilidade usou APP_ENV=test e a fixture Mercado Pago troca para development, recusando o cofre sintético antes do teste. A execução foi interrompida e reproduzida com -x; causa delimitada em IntegrationCipher. Repetição com APP_ENV=development e chaves exclusivamente sintéticas: **20 passaram, 1 skipped** em test_mercadopago_projections.py e test_tenant_commerce.py, em 243,48s. O caso skipped exige PostgreSQL; os demais usaram somente bases sintéticas SQLite. A regressão A/B nova foi adicionada após a coleta dessa execução e passou separadamente (1 caso).

## Prova de origem e candidatos

- Os **274 arquivos frontend** no pacote fonte remoto da web vigente correspondem byte a byte ao Git e93c1bb4. Só page.tsx foi substituído no pacote novo.
- O main.py efetivo da API tem SHA256 `d5589b1f93d32e523835ebfd61b125203c8eff448a8ba28087861417afa678db`. Difere do main.py local por hotfixes de upload aplicados em runtime. O preparador exige esse hash e equivalência AST dos quatro blocos financeiros antes de transplantar somente PaymentFinancialFilter, export_payment_orders, list_payment_communications e _payment_dashboard_data. Prova AST posterior mantém todos os outros blocos, inclusive register_folder_photo_asset/import_photo_source.
- main.py candidato: SHA256 `1c30d20f83140ab30644f4bfbbe473bfe1f3ba772a78c59136d4bf3777f277cd`.
- Pacote fonte/operador SHA256 `2ec43759f9d8c7de31bd905cd35522091eea0b6d86f90d9c727a2c8ca9c9dfbc`, conferido no servidor. Diretório remoto exclusivo `/home/ubuntu/pyp-hotfix-sales-filters-20261201`.
- API candidata `sha256:958f95f166ccc9bdfde9ecf04d07e1e36b619bbb0a8fe422181fb2fcea2090f0`; derivada da API ativa daf398d3. Comparação em containers sem rede/volumes: **222 módulos**, somente main.py diferente; dependências idênticas. Importação/OpenAPI isolados com configuração sintética passaram e anunciam seleção/meio nos endpoints.
- Web candidata `sha256:4bf6701ec3bdd13a0ceb3bae73b26b48f762527d5a48fa50d250b5515296be92`; derivada da web ativa 580817c2, mantendo runtime/lockfile. Build ARM64 passou compilação, TypeScript e 27 páginas. Smoke sem rede/volumes/portas publicadas: /api/health, /admin e /admin/payments 200. Container de smoke removido após verificação.

## Plano operacional e rollback

Inventário apresentado ao proprietário antes das operações: somente API/web de `markina.pickyourpic.com.br`, portas internas 8000/3000, nginx Markina existente 127.0.0.1:8080. Preservar banco, Redis, workers, fotos, filas, proxy compartilhado e serviços Firefly/terceiros. Sem migration, alteração de credenciais, estado financeiro ou dependências. Recriação individual pode causar breve indisponibilidade de API/web.

Prepare executado sob lock global pelo operador exclusivo; modelos efetivos e recibo protegidos em `/var/lib/markina-gallery/deploy-state/hotfix-sales-filters-20261201`. Baselines API daf398d3 e web580817c2 comprovadas. Operador preserva contrato de ambiente, mounts, portas, segurança, limites, redes e IDs dos outros containers. Antes da troca, nginx registrou zero mutações de upload nos três minutos consultados.

Aplicação: `sudo python3 -B /home/ubuntu/pyp-hotfix-sales-filters-20261201/scripts/hotfix_sales_filters_runtime.py apply --service api --api-idle-confirmed`, depois equivalente para web sem flag de API. Cada chamada obtém lock e revalida identidade/imagem/modelo.

Rollback individual: mesmo comando com `rollback --service web`; API com `rollback --service api --api-idle-confirmed` após conferir ausência de requisições ativas. Baselines e modelos anteriores preservados, sem exclusão de dados. Não executar Compose genérico da branch SaaS.

## Publicação e verificação autenticada

Em 01/12/2026, aplicação individual API e depois web pelo operador acima. Ambos os recibos retornaram healthy=true, configuration_preserved=true, raw_contract_preserved=true e other_ids_preserved=true. Imagens finais são exatamente as candidatas 958f95f1 (API) e 4bf6701e (web). Configuração efetiva e IDs dos outros containers preservados em cada troca. Sem migrations ou escrita financeira.

Snapshot posterior: API/web healthy, RestartCount=0, zero tracebacks e HTTP500 no trecho dos logs desde os novos inícios. /api/health, /admin e /admin/payments públicos retornaram 200. Worker geral, indexador, ajuste, banco e Redis estavam healthy; reinícios acumulados do worker/indexador são anteriores e não foram zerados nem tratados como corrigidos por este hotfix.

Validação pela sessão real de fotógrafo no Chrome, em aba temporária própria sem controlar a aba de outro chat:

- Filtro financeiro contém Seleções em aberto; opções são agrupadas em Seleções e Pedidos e pagamentos.
- Provedor e meio contém PIX do sistema, Mercado Pago agregado, Mercado Pago PIX e cartão, histórico InfinitePay.
- Seleções em aberto retornou **30 cartões de seleção, zero cartões de pedido**, origem limpa/desabilitada e nenhum alerta.
- Com situação Todos: Mercado Pago PIX exibiu **1 pedido visível**, cartão **2**, PIX do sistema **12 visíveis**. Nenhum cartão visível teve origem diferente da selecionada; nenhum filtro financeiro exibiu carrinho. Os 12 PIX são a página visível, não contagem integral presumida.
- Inspeção visual dos controles em tema escuro e estado das seleções realizada. Nenhuma confirmação, recusa, entrega, alteração de cliente, download de CSV real ou envio de mensagem foi executado. CSVs foram validados com fixtures sintéticas.

## Pendências de revisão e integração

Hotfix implementado, validado e publicado. Não sincronizar/arquivar specs antes de revisão humana. Futura release de desenvolvimento deve incorporar o patch financeiro desta branch e preservar os hotfixes de upload efetivos; esta execução não alterou a worktree SaaS. O manifesto histórico do bridge não foi reescrito para ocultar a intervenção: consultar o recibo exclusivo deste hotfix nas próximas releases.
