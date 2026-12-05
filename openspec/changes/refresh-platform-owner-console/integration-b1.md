# Integração de UI, Aparência e B1

## Context

O proprietário pediu em 04/12/2026 a UI mais recente baseada no Google Stitch junto do backend publicado, preservando também os hotfixes instalados durante os blocos operacionais. A candidata usa a árvore B1 `dc3806c2c62e12ae3a4b2d02754639d3ed501efc`, a UI da PR #458 `56488485a4ccf8f8d24eed50ce934a7fab147fc4` e a evolução local `bind-tenant-appearance-palettes` de `D:/pyp-tenant-appearance-palettes`.

A evolução posterior estava fora dos commits da PR: modal com dez paletas, persistência por fotógrafo, Claro/Escuro individual, tokens e bootstrap SSR. Os 36 arquivos selecionados da fonte foram congelados por hash fora do Git e conferidos intactos depois do porte. O diff alheio `next-env.d.ts` não foi importado. A worktree fonte e o checkout raiz não foram alterados. Os três arquivos de fechamento B1 indicados pelo proprietário permaneceram com os mesmos hashes e fora do índice.

## Decisions

- Reconciliar a UI por três vias com a B1; preservar ledger, reautenticação, ações e estados de backup, carteira finita, filtros financeiros, Termos, upload e arquivo frio. Não substituir o frontend corrente pela árvore antiga.
- Manter a publicação B1 47443911200 encerrada. A paleta usa uma única migration aditiva `20261204_0134` após `20261201_0133`; o ramo antigo `20261128_appearance_palette` não foi importado. Rollback de aplicação preserva coluna/dados.
- Preservar a cadeia protegida B1 0127–0133. Seu helper continua recusando a imagem com head 0134 antes de acessar o banco. A regressão foi atualizada para exigir essa recusa; nenhuma allowlist de deploy foi ampliada. O canal API/web convencional também continua fixando 0126. A publicação desta nova candidata exige caminho compatível, inventário e autorização operacional próprios.
- Reutilizar o seletor de Tenant existente, ampliando somente a revisão reconhecida para 0134 com as mesmas três relações suplementares e prova local correspondente. Não criar engine, worker, fila, seleção por arquivo nem formulário de restore de Tenant nesta integração.
- Prévia local SHALL usar apenas fixtures explicitamente identificadas. Estado simulado não comprova backup, callback, restauração ou cobrança operacional. Scheduler, destino, credenciais, dados e serviços de produção permanecem sem alteração.

## Tasks

- [x] I.1 Compor a UI #458 e a evolução de Aparência sobre a B1 e preservar os hotfixes e fontes.
- [x] I.2 Validar os contratos e a composição local, incluindo schema e roundtrip sintético A/B.
- [ ] I.3 Concluir a conferência visual humana da nova composição. Prévia HTTP e contratos automatizados estão verificados; o navegador automatizado foi interrompido pela proteção de URL.
- [x] I.4 Publicar somente os commits da integração em branch de trabalho após gates locais e obter CI do SHA exato; parar de consultar quando apenas aguardando CI. PR draft #508, SHA 6fbdc4a7, CI #1687 conferido após retorno do proprietário.
- [ ] I.5 Após CI/revisão, inventário e autorização aplicáveis, publicar pelo caminho compatível e verificar as telas autenticadas.

## Validation

- **CI integrada verificada:** [CI #1687/run 47453615925](https://github.com/conradodeita/markina-gallery/actions/runs/47453615925), evento pull_request, SHA `6fbdc4a7b265c275833c96500641538e15fb8ba8`, status completed/conclusion success. Aprovaram frontend, backend-quality, quatro shards backend, agregador backend, runtime-images amd64/arm64, Gitleaks, OpenSpec, política de inventário e gemma-runtime. Jobs de preflight, artefato de produção e release ficaram skipped: esse run não publica, não fornece imagem operacional aprovada nem autoriza alterações no servidor. PR #508 permanece draft/open e sem revisão humana registrada. O resultado foi trazido pelo proprietário; não houve polling paralelo enquanto se aguardava CI.

- Fonte base e hotfixes: a main consultada continuava em dc3806c2 e contém a reconciliação `d13cdab6`. Inventário remoto READ ONLY confirmou os nove serviços B1 saudáveis; hashes de `main.py`, `media.py`, `payment_availability.py`, `photographer_credits.py` e `photographer_onboarding.py` iguais à árvore publicada. API/web não possuem mounts de código sobrepondo as imagens. Nenhuma leitura de conteúdo secreto ou mídia foi feita nesse inventário.
- Frontend da composição final: **68 testes em nove módulos** (paletas, bootstrap, shell/layout, Console, Créditos, recuperação fria, marca e PWA); **153 em sete módulos** (Configurações, Monitor, layout, biblioteca/carrinho, filtros financeiros e editor). Build Next 16.4.5, TypeScript e lint integral passaram; lint tem zero erros e 33 avisos. A matriz de contraste de dez paletas × Claro/Escuro passou, mínimo dos estados 4,71:1 e dos textos medidos acima de 4,5:1.
- A primeira suíte ampla, anterior ao porte de paletas, teve 779 aprovados e três falhas locais: timeout do caso de 101 pastas, espera do Monitor e ausência de dois arquivos Compose na cópia de testes. Os dois primeiros passaram isoladamente e na suíte final dirigida com orçamento local de 20s; os arquivos Compose versionados foram copiados e os três testes de marca passaram. Nenhum timeout global ou regra do produto foi alterado para mascarar as falhas.
- Backend: os 13 contratos tenant-scoped de configuração passaram; 20 testes de grafo B1/inventário passaram após preservar a recusa da nova imagem pelo canal encerrado; 63 contratos de dispatch/callback/recibo/launcher/schema passaram, com 20 skips explícitos de PostgreSQL externo; 12 contratos de upload e filtros/grupos financeiros passaram em SQLite efêmero exclusivo. A primeira execução dos testes HTTP com SQLite em memória falhou por conexões sem tabela; a execução aceita usa arquivo efêmero sintético próprio. Ruff passou nos arquivos backend alterados.
- Prova PostgreSQL 17.11/Restic/Rclone local, run sintético `08b5f9c301b542c28eea603876dc311f`: cadeia até 0134 aplicada em namespace sem rede externa/portas, enum inválido recusado, A recuperado e B preservado, paletas verificadas, 498 FKs físicas e checks suplementares, origem corrente inalterada e caso inconsistente recusado. Cleanup confirmou ausência dos dois containers próprios e bancos temporários. Código montado readonly, sem dados/serviços de produção. A primeira tentativa do operador carregou o módulo da imagem antiga pelo cwd /app; recursos foram removidos e a execução aceita fixou cwd /code com a fonte montada.
- OpenSpec estrito passou nas quatro changes de UI/Aparência e na change de backup. Diff-check passou. Revisão de escopo preserva os arquivos B1 alheios; Gitleaks da CI continua um gate próprio, sem alegar execução local do binário ausente.
- Manutenção proporcional: foram preservados os corpos dos helpers adjacentes extraídos pela fonte de Aparência; nenhuma limpeza geral, nova engine ou alteração de processamento/financeiro foi introduzida.

## Preview

A candidata também inclui `load-overview-before-storage`: resumo, armazenamento e carteira independentes na Visão Geral. Diagnóstico READ ONLY confirmou 14,73 s na coleta física fria e 4,52 ms no COUNT; os testes de pendência/falha, compatibilidade da API, build e lint passaram. O card mostra “Calculando…” e recebe um snapshot concluído; não interpola progresso. Evidência detalhada na change própria. Nenhuma publicação dessa correção foi realizada.

Índice: `http://127.0.0.1:3147/`. Visão Geral: `http://127.0.0.1:3148/admin` → Opções da conta → Aparência. Console: `/admin/platform`, seção Armazenamento externo e recuperação. Fotógrafo: `/admin/credits`, Recuperação de arquivos frios. Todas essas telas usam fixtures; URLs HTTP 200 conferidos. PATCH da fixture ruby e sua presença no bootstrap SSR foram conferidos, sem persistência real.

Arquivo frio solicita pasta/ciclo inteiro por 30 dias, progresso por arquivo, reserva durante execução, débito somente no cenário de sucesso, liberação em falha e retenção da reserva em incerteza. Esses estados são selecionados manualmente no índice, sem simular prova operacional. A UI atual não possui formulário de restauração lógica por Tenant.

A inspeção visual atual não está concluída: o navegador integrado ficou indisponível após interrupção e a tentativa nativa foi interrompida por não conseguir determinar o URL atual. Nenhuma captura anterior à composição é prova visual da UI final. O anúncio do modal por leitor de tela real também continua pendente na task 3.3 de Aparência.

Após o retorno do CI, a nova conexão Browser e sua documentação de recuperação também responderam `Local browser access is unavailable for this chat`. A task visual permanece aberta, sem contornar a proteção. A prévia HTTP identificou novamente o SHA 6fbdc4a7 e fixtures sem conexões de produção.

O proprietário respondeu que há ajustes necessários e apontou ausência do Monitor. O código já contém `/admin/system-monitor` e `MonitorLink`, condicionado às capabilities técnicas metrics/tree/incidents/export. A fixture antiga respondia somente read_monitor=false; as quatro permissões ficavam falsas e o link era ocultado. A correção foi feita somente no harness externo ao Git: capabilities técnicas sintéticas explícitas, métricas sem coleta, árvore de duas contas sintéticas e relatórios JSON/texto rotulados. Cinco endpoints e a página responderam HTTP 200; não há prova visual automatizada nem concessão real de permissão. A UI ainda não recebeu aceite; o proprietário informou que tem outras dúvidas funcionais a esclarecer.

## Owner wallet decisions — 04/12/2026

O proprietário confirmou a intenção de usar carteira finita e experimentar o mesmo fluxo de um fotógrafo: saldo/reservas/consumo autoritativos, bloqueio de novos uploads sem saldo e concessões próprias explícitas pelo controle global. Não há reposição automática; sua administração global permanece independente do saldo. Esses contratos estão implementados em use-finite-owner-credits, cuja conversão operacional continua pendente.

Também aceitou a proposta de reconhecer o acervo anterior por um par consolidado de abertura: concessão histórica +N e contabilização histórica −N, com efeito líquido zero, data de corte, referência e inventário de fotos elegíveis. Isso é uma decisão de produto **a especificar e implementar em change própria antes da execução**; não existe no SHA aprovado pelo CI #1687 e não autoriza escrever no ledger real. Não usar o COUNT diagnóstico de 8.415 como inventário de fotos cobráveis verificadas. Preservar movimentos anteriores, pedidos isentos e proteção contra repetição. O plano atual de conversão não contém esse par; não executá-lo alegando que a nova decisão já está atendida.

## Publication readiness

Restam a conferência visual/revisão humana e o caminho operacional compatível com a base 0133 e a adição 0134. Antes de solicitar autorização de deploy, preparar o caminho protegido e apresentar inventário atualizado, SHA/imagens, schema, serviços afetados, capacidade, portas/domínio existentes e rollback. Os gates atuais recusam a candidata: o canal comum fixa 0126 e a B1 encerrada fixa 0133. Não relaxar esses contratos nem reabrir o run B1. A publicação não deve ativar scheduler, destino, dispatch seletivo, credenciais ou fase de dados por consequência implícita.

A abertura histórica da carteira adiciona preparação/implementação própria à futura conversão. Concluir a mudança da UI não comprova essa abertura, a task 3.7c ou a operação real de arquivo frio. Uma autorização operacional deverá identificar separadamente quais dessas ações estão incluídas.

Plano do caminho pós-B1 em `../add-post-b1-ui-release/`: proposal, delta de deployment-operations, design e tasks. O adaptador está implementado e testado localmente; validation.md e operational-plan.md registram os gates e a lacuna de recuperação após troca parcial. Nenhuma instalação remota ou deploy foi executado. O CI #1687 continua vinculado ao código 6fbdc4a7; os registros posteriores de CI, revisão e planejamento permanecem locais, sem novo push para disparar CI apenas por recibo.

O feedback posterior originou **deltas reais de aplicação**, distintos desses recibos: Monitor no shell técnico Stitch e filtro legado condicionado ao histórico da própria conta. Contratos, regressões antes/depois, 96 testes frontend/oito backend, build/lint/TypeScript e limites estão em `../refresh-photographer-overview/ui-review-20261204.md`. São alterações locais posteriores ao CI #1687 e exigem CI do novo SHA após consolidar a revisão. O aceite visual continua aberto.

## Recovery dependencies

3.7c permanece aberta. A prova operacional global 46916820161, schema 0126 e cleanup verificado, e as provas sintéticas anteriores são preservadas nos respectivos escopos. O snapshot histórico não é automaticamente migrado para 0134. No host, a configuração global tem diretório 0700 e os três arquivos 0600, mas `selective-ledger-dsn` está ausente. API/worker não têm IDs GitHub App nem mount da chave, e scheduler/dispatch seletivo estão desativados. O launcher protegido lê a origem fixa markina-gallery/db; não presumir origem sintética ou autorização para dados reais. Origem/snapshot compatíveis, provisionamento, inventário/capacidade, dispatch, callback e cleanup protegido seguem gates operacionais próprios.


## Estado atual da conferência automatizada

O Browser voltou a funcionar após as tentativas anteriores. Monitor novo observado em desktop/390 px, tema e menu; Aparência com dez paletas e salvar/reload na fixture; Console, filtros sem legado alheio e estados de reserva/sucesso/falha/incerteza do arquivo frio conferidos. Tudo usa fixtures explícitas. Conferência humana ainda pendente. O código posterior ao CI #1687 exige CI próprio; ver `../refresh-photographer-overview/ui-review-20261204.md` e `../add-post-b1-ui-release/validation.md`.
