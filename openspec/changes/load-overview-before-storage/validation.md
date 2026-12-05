# Validation

## Diagnóstico — 04/12/2026

O código do módulo de armazenamento no container API corresponde à B1 publicada `dc3806c2`. Um processo diagnóstico isolado usou transação PostgreSQL REPEATABLE READ READ ONLY, timeout de statement de 10 s e rollback, sem emitir IDs, conteúdo de mídia, credenciais ou dados pessoais. No contexto agregado autorizado: COUNT de 8.415 fotos em **4,52 ms**; coleta física fria em **14.730,42 ms**, com cinco SELECTs somando 31,38 ms; coleta em cache em **2,04 ms**, resultado idêntico. Isso delimita o atraso observado à coleta física síncrona, não ao COUNT. Não mede a latência total HTTP nem garante o mesmo tempo para outros tenants.

O resumo publicado aguardava a medição antes de responder, e a UI aguardava esse resumo. O cache existente de 30 s permanece; o valor do card é um snapshot, sem contador contínuo.

## Regressões e qualidade

- Antes da implementação, as duas regressões novas da API falharam: a projeção rápida ainda chamava o coletor e o endpoint próprio retornava 404. As regressões da UI também falharam antes da separação das chamadas.
- Depois da implementação: **quatro testes backend** do resumo/storage aprovados, incluindo contrato completo anterior, isolamento por tenant, resposta privada, projeção sem coleta e recusa anônima antes da medição; seis warnings preexistentes. Ruff dos dois arquivos passou.
- **46 testes frontend em três módulos** (Visão Geral, Plataforma e Créditos) aprovados; os 14 da Visão Geral incluem promessa de medição pendente e falha 503 sem bloquear a tela ou repetir a consulta. ESLint dirigido passou. Build Next 16.4.5 e TypeScript passaram na cópia isolada da candidata.
- OpenSpec estrito e diff-check passaram. A revisão do diff restringiu código aos dois endpoints/consumidor e testes; não altera schema, autorização, cache ou custo da coleta física. As evidências da composição de Aparência, hotfixes e recuperação PostgreSQL permanecem em `../refresh-platform-owner-console/integration-b1.md`; esta mudança não altera esses modelos ou a migration.

## Prévia e limites

HTTP 200 confirmado em `http://127.0.0.1:3148/admin`, `/admin/platform` e `/admin/credits`. O backend da prévia em `http://127.0.0.1:3147` contém somente fixtures: medição responde após atraso artificial de 2 s para permitir conferir o estado pendente. Esse atraso não é benchmark nem operação real. A inspeção visual automatizada está bloqueada pela proteção de URL do navegador; nenhuma captura antiga comprova a composição atual.

Nenhum deploy foi executado. A confirmação de latência após publicação exige candidata aprovada e sessão autenticada. O [CI #1687/run 47453615925](https://github.com/conradodeita/markina-gallery/actions/runs/47453615925) aprovou exatamente o SHA `6fbdc4a7b265c275833c96500641538e15fb8ba8` da PR draft #508, incluindo frontend, backend, imagens de runtime, OpenSpec e Gitleaks; o resultado foi conferido após retorno do proprietário. Preflight, artefato operacional e release de produção ficaram skipped. Revisão humana e publicação continuam pendentes. Nenhum dos três arquivos locais de fechamento B1 pertence a esta mudança.
