# Resultados de validação

## Escopo e data

Validações locais da change `bind-tenant-appearance-palettes`, em 28/11/2026. Nenhuma migration foi aplicada a banco compartilhado, nenhum dado de cliente foi lido ou alterado e não houve commit, push, merge ou deploy.

## Contratos e backend

- `backend/tests/test_tenant_configuration.py`: **13 passed**, seis avisos de depreciação preexistentes do FastAPI, 180,21 s. A cobertura usa tenants sintéticos e confirma paleta enum, isolamento, default neutro e resposta pública allowlisted.
- Ruff e `py_compile` dirigidos aos arquivos de backend alterados passaram no checkpoint anterior. O código de backend não mudou desde essa execução.
- A migration `20261128_appearance_palette` é aditiva, com default neutro e down revision `20261113_0126`. Ela não foi aplicada. O rollback documentado reverte o código mantendo a coluna e seus valores; não executar o downgrade que remove a coluna como parte do rollback da aplicação.

## Frontend, contraste e acessibilidade

- `npm run check:appearance-contrast`: passou para **10 paletas × Claro/Escuro**. O verificador calcula os quatro estados semânticos contra canvas, superfície, superfície sutil e fundos de estado, inclui o `color-mix` do erro de compra e verifica que os consumidores selecionados usam os tokens. Mínimos atuais: texto de destaque 7,89:1; texto normal 9,92:1; secundário 6,28:1; links/marca 5,40:1; estados 4,71:1; texto em botões 6,10:1; bordas essenciais 3,09:1; foco 5,95:1; texto sobre fotografia 7,02:1. O mínimo de texto medido continua acima de 4,5:1.
- A revisão dos consumidores ajustou badges do Monitor (saúde/atenção/erro), passos concluídos de onboarding/endereço, estado de encerramento, avisos de créditos e ações/superfícies da biblioteca, carrinho e galeria pública para cores semânticas da paleta. Os controles desabilitados mantêm as cores com contraste do tema, sem opacidade de texto reduzida.
- `npm test -- app/theme-control.test.tsx`: **10 testes passaram** (3,62 s), cobrindo modo Claro/Escuro, seleção de dez paletas pelo fotógrafo, cliente sem escolha de paleta, teclado, salvamento/falha, bootstrap do modo e troca de paleta entre galerias mantendo modo local.
- `npm test -- app/admin/overview-shell.test.tsx`: **4 testes passaram**. O contrato do shell Stitch confirma que o menu do fotógrafo oferece o botão `Aparência` e que o menu do proprietário/Créditos não oferece seleção de paleta. O seletor fica em **Opções da conta → Aparência** no novo `OverviewShell`.
- A prévia local em Webpack respondeu HTTP 200 nas rotas `/admin` e `/admin/settings`. O layout e o seletor são servidos pelo worktree da change; o backend local em `127.0.0.1:8000` não estava iniciado, então a leitura/salvamento da paleta e dados de sessão não foram verificados.
- Uma execução agrupada de oito arquivos de UI teve **101/102 testes aprovados**; o teste `carrega resumo, incidentes e árvore sem disputar as duas leituras disponíveis` do Monitor falhou uma vez sob execução agrupada. Ele passou em reexecução isolada, e o arquivo inteiro do Monitor passou (**21/21**). A causa da falha agrupada não foi comprovada; não houve alteração de lógica do Monitor para mascará-la.
- `npx eslint scripts/check-appearance-contrast.mjs`: passou. `openspec validate bind-tenant-appearance-palettes --strict`: passou. `git diff --check`: passou com avisos LF/CRLF já observados em arquivos de frontend.
- ESLint dirigido aos arquivos TypeScript alterados passou.
- O modal usa amostras decorativas, rótulos textuais, estado selecionado sem depender somente da cor, foco visível e cartões responsivos. Controles desabilitados mantêm texto sem opacidade reduzida; título sobre fotografia usa scrim escuro sem modificar os pixels da imagem.
- Na tentativa de 28/11, a prévia visual não pôde ser aberta porque CUA retornou `Local browser access is unavailable for this chat`. Em 29/11 a inspeção manual local foi concluída parcialmente em desktop e viewport móvel; leitor de tela e aplicação da paleta tenant-scoped antes da exibição da marca continuam sem comprovação. O bootstrap pré-pintura de Claro/Escuro está verificado na subseção seguinte; task 3.3 permanece aberta.

### Inspeção visual manual — 29/11/2026

- Chrome abriu a UI nova do fotógrafo na URL local `http://127.0.0.1:4173/admin`, servida pelo worktree desta change. O menu da conta expôs `Aparência` e abriu o modal de dez paletas.
- A inspeção visual cobriu modo escuro e modo claro no desktop e o modal em viewport responsivo Chrome de **390×844**. Em mobile, as opções aparecem em duas colunas dentro da área rolável; as dez opções ficam acessíveis ao rolar, o rodapé com `Cancelar`/`Salvar paleta` permanece visível e não houve corte horizontal nem sobreposição visual aparente.
- Títulos, descrições, rótulos, amostras, estado selecionado, botões e foco visível permaneceram distinguíveis nas capturas. O foco de teclado foi observado na opção selecionada e no botão `Cancelar`. A movimentação por setas está coberta pelo teste focado existente; não foi repetida manualmente.
- A janela `Aparência` foi fechada por `Escape`/`Cancelar`; não foi acionado `Salvar paleta`, não houve chamada PATCH iniciada pelo fluxo do modal e não foi feita migration ou operação de banco. O modo local foi restaurado para escuro após a inspeção.
- A árvore de acessibilidade do Chrome/Windows expôs a estrutura da página e os nomes da navegação; porém, a tentativa de abrir o modal por índice falhou porque o controle não tinha geometria de clique, e Tab não moveu o foco para fora da barra de endereço. Portanto, o anúncio do modal por leitor de tela não foi comprovado manualmente. O contrato nativo de `<dialog>`, `aria-labelledby`, `radiogroup`/`radio`, `aria-checked` e nomes acessíveis foi revisado no código, além dos testes focados já registrados acima.
- Checkpoint anterior do bootstrap (antes da resolução SSR abaixo): a rota `/admin` já comprovava o modo Claro/Escuro em `<head>`, mas não a paleta tenant-scoped; o layout aninhado permanecia atrás da verificação de sessão. Esse resultado foi substituído pela prova do bootstrap SSR descrita adiante.

## Build e typecheck — checkpoint anterior à extração

Os erros descritos abaixo foram observados antes da extração dos exports App Router registrada nas seções seguintes; não representam o estado atual da change.

- `npx tsc --noEmit` e `next build --webpack` encontram exports não permitidos pelo App Router em duas páginas sem diff nesta worktree: `frontend/app/admin/settings/page.tsx` exporta `calculateWatermarkPreviewFontSize` e `frontend/app/admin/system-monitor/page.tsx` exporta `Trend`. São erros existentes no branch de base visual e independentes desta change; não foram corrigidos aqui para evitar ampliar o escopo.
- A tentativa padrão de build com Turbopack também não resolveu o pacote Next através da junction de dependências compartilhadas usada nesta worktree. O teste Webpack compilou a aplicação, mas falhou na verificação de tipos das páginas acima.
- A tentativa Webpack precisou de uma alteração local temporária em URLs de fontes para compilar; a alteração foi restaurada ao conteúdo original e o SHA-256 original foi confirmado.
- Naquele checkpoint, task 4.1 permaneceu aberta por esses erros; a situação foi revista após a extração e o build subsequente.

### Diagnóstico dos exports App Router — 29/11/2026

- A causa dos erros preexistentes estava delimitada no código: `frontend/app/admin/settings/page.tsx` exportava o helper puro `calculateWatermarkPreviewFontSize`, e `frontend/app/admin/system-monitor/page.tsx` exportava o componente `Trend`; o App Router restringe os exports de módulos `page.tsx`.
- Os consumidores estáticos localizados eram cada página e seu teste correspondente (`page.test.tsx` e `monitor.test.tsx`). Os símbolos foram movidos sem alterar os corpos ou comportamento, e os testes passaram a importá-los dos módulos adjacentes.

### Validação da extração de exports — 29/11/2026

- `calculateWatermarkPreviewFontSize` foi movido para `frontend/app/admin/settings/watermark-preview-font-size.ts`; `Trend` foi movido para `frontend/app/admin/system-monitor/trend-chart.tsx`. Comparação com `HEAD` confirmou correspondência exata dos corpos originais, ignorando somente quebras de linha; páginas e testes importam os novos módulos e as páginas mantêm somente o export padrão permitido pelo App Router.
- `npx tsc --noEmit`: passou após a extração.
- ESLint direcionado às páginas, módulos auxiliares e testes: sem erros; permanece um aviso preexistente `@next/next/no-img-element` em `settings/page.tsx:350`.
- `npm test -- app/admin/settings/page.test.tsx app/admin/system-monitor/monitor.test.tsx`: 34/35 passaram; o teste de carregamento da árvore do Monitor não encontrou a linha do fotógrafo durante a execução agrupada. `npm test -- app/admin/system-monitor/monitor.test.tsx` isolado passou, **21/21**. A falha ocorre na mesma área intermitente anteriormente registrada; nenhuma mudança de comportamento do Monitor foi feita.
- `openspec validate bind-tenant-appearance-palettes --strict` e `git diff --check`: passaram após a extração.
- `next build --webpack`, em cópia isolada no D: com dependências físicas, compilou a aplicação, concluiu o typecheck, gerou as 27 páginas e finalizou o rastreamento standalone sem avisos. A execução anterior em cópia com junction também compilou, mas foi substituída como evidência do pacote standalone porque alertou que 27 arquivos externos não seriam incluídos.
- Diagnóstico anterior ao bootstrap SSR: sem uma fonte tenant-scoped no primeiro paint, a leitura `neutral` poderia piscar antes da marca, e um cache local poderia misturar identidades ao alternar contas. Esse diagnóstico foi superado pelo bootstrap autenticado no servidor descrito abaixo; páginas públicas por capability continuam aplicando paleta somente após ler o contrato autorizado da galeria, sem cache entre tenants.
- O modal usa `<dialog>`, `aria-labelledby`, `radiogroup`/`radio`, `aria-checked` e nomes acessíveis; os testes automatizados focados cobrem os papéis e a navegação por teclado. A leitura por tecnologia assistiva não foi executada: a árvore de acessibilidade do Chrome estava disponível, mas a automação de interface não conseguiu abrir o diálogo para inspeção manual nesse modo. Não se declara validação manual por leitor de tela.

### Bootstrap SSR tenant-scoped — 29/11/2026

- A prova inicial no layout aninhado falhou: o `SessionBoundary` global entrega apenas “Verificando sua sessão…” no HTML inicial e não libera o shell filho antes de a sessão ser validada. O bootstrap foi movido ao `<head>` do `RootLayout`, antes do `SessionBoundary`, mantendo o gate e a proteção existentes.
- Com Cookie presente, o servidor encaminha a requisição somente ao `API_ORIGIN` configurado, com `cache: no-store`, timeout de 800 ms e retorno reduzido à enumeração `AppearancePalette`. O script fica depois do `themeBootstrap` Claro/Escuro e antes de `<body>`; nenhum Cookie, ID tenant ou campo privado da resposta é incluído no HTML. Sem Cookie, a API não é chamada e `neutral` permanece como fallback.
- O teste ponta a ponta usou somente API mock local e Cookie/tenant sintéticos. O pacote standalone respondeu HTTP 200: para a sessão sintética, a paleta `green` e o marcador de bootstrap aparecem no `<head>` entre o script de modo e `<body>`; o Cookie e o campo sentinela `tenant_id` não aparecem. Sem sessão, a resposta manteve `neutral` e não continha marcador nem paleta tenant. O teste automatizado confirma que `AppearanceToolbar` consome o marcador sem sobrescrever a paleta durante a hidratação.
- Uma tentativa diagnóstica inicial do `server.js` foi iniciada sem `API_ORIGIN` no ambiente de execução; o helper caiu no default local `127.0.0.1:8000` com Cookie sintético e a resposta não trouxe paleta. Foi apenas leitura `GET /branding`, sem mutação e sem dado de tenant no HTML. Essa tentativa não é usada como evidência; o resultado aceito foi repetido com API mock explícita em build e runtime.
- `npm test -- app/appearance-bootstrap.test.ts app/theme-control.test.tsx app/pwa-contract.test.ts app/session-boundary.test.tsx`: **52/52 passaram**. `npx tsc --noEmit`, ESLint direcionado, `npm run check:appearance-contrast`, `openspec validate bind-tenant-appearance-palettes --strict` e `git diff --check` passaram. O contraste mínimo continua em 4,71:1 para estados e acima de 4,5:1 para todos os pares de texto medidos.
- `next build --webpack` com dependências físicas já existentes no D:, `outputFileTracingRoot` isolado e `API_ORIGIN` mock: compilação, TypeScript, 27 rotas e rastreamento standalone concluídos sem avisos; o `server.js` standalone foi executado na porta temporária 4218 e passou às duas verificações SSR. A leitura da API mock foi local; latência/availability da API real ainda não foi medida.
- A leitura de `headers()` no layout raiz torna as rotas de aplicação renderizadas dinamicamente; a consulta à API acontece somente quando há Cookie. Validar latência com configuração de release antes do deploy. Nenhuma configuração real, migration, dado de cliente, commit, push, merge ou deploy foi alterado.

## Gates restantes

1. Corrigir ou isolar os exports inválidos das duas páginas no trabalho responsável pelo branch base, sem misturar essa manutenção à change de aparência.
2. Comprovar manualmente o anúncio do modal por leitor de tela. O bootstrap SSR tenant-scoped e o fallback sem sessão foram verificados em pacote standalone sintético; validar latência com o `API_ORIGIN` de release no preflight. A inspeção visual desktop/mobile foi feita em 29/11/2026.
3. Reexecutar `openspec validate bind-tenant-appearance-palettes --strict`, `git diff --check` e verificações diretamente afetadas após qualquer alteração subsequente.
4. Manter a change aberta para revisão humana antes de sincronizar specs principais ou arquivá-la.

## Validação dos artefatos

- `openspec validate bind-tenant-appearance-palettes --strict`: aprovado após separar os requisitos de contraste e legibilidade.
- `git diff --check`: aprovado; Git emitiu apenas avisos de conversão LF/CRLF para quatro arquivos de frontend já alterados.

### Tema claro padrão e valor legado `system` — 30/11/2026

- A decisão do proprietário é usar Claro por padrão e ignorar a preferência legada `system`, sem apagar a chave. `themeBootstrap`, `readThemePreference`, `readTheme` e `ThemeControl` agora aceitam somente escolhas explícitas `light`/`dark`; nenhuma mudança de `prefers-color-scheme` altera o tema.
- Regressões em `frontend/app/theme-control.test.tsx` cobrem preferência ausente com o dispositivo em Escuro e valor legado `system`, verificando o modo Claro, ausência de listener de mudança do sistema e preservação da chave. O teste de modo salvo ainda cobre a escolha explícita Escuro.
- Validação focal: `frontend/node_modules/.bin/vitest.cmd run app/theme-control.test.tsx` — **12/12 passaram**; `frontend/node_modules/.bin/eslint.cmd app/theme.ts app/theme-control.tsx app/theme-control.test.tsx` — **passou sem erros**. Sem instalação, build ou CI.
- A task 3.3 permanece aberta: anúncio real por leitor de tela ainda requer inspeção humana; esta regressão sintética não substitui esse gate.

## Integração B1, UI e hotfixes — 04/12/2026

A fonte local de Aparência foi portada para a candidata sobre B1 dc3806c2, preservando a PR Stitch 56488485 e os hotfixes reconciliados em d13cdab6. Os 36 arquivos da fonte permaneceram intactos por hash. Migration única 20261204_0134 após 0133; nenhum ramo Alembic antigo foi importado. O canal B1 encerrado continua recusando a nova imagem antes de acesso ao banco, com regressão validada.

A composição passou 68 testes de aparência/bootstrap/Console/créditos/PWA e 153 de consumidores de UI; build Next/TypeScript, lint sem erros e matriz de contraste passaram. Backend: 13 contratos tenant-scoped, 20 de grafo/inventário, 63 de dispatch/callback/schema (20 skips explícitos por PostgreSQL externo) e 12 dos hotfixes de upload/financeiro passaram. A prova PostgreSQL/Restic/Rclone sintética 08b5f9c301b542c28eea603876dc311f aplicou a cadeia até 0134, verificou paletas A/B, recuperação de A, preservação de B, 498 FKs físicas e checks suplementares, enum inválido recusado e cleanup completo. Nenhuma operação de produção.

A prévia tem fixtures e bootstrap SSR ruby verificados por HTTP; a inspeção visual automatizada atual foi interrompida pela proteção de URL do navegador. Leitor de tela e validação visual humana permanecem abertos. Evidência, escopo e gates de publicação em ../refresh-platform-owner-console/integration-b1.md.
