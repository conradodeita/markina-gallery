# Design

## Context

A change local preexistente `add-metallic-appearance-presets` fornece quatro acabamentos no navegador e mantém Claro/Escuro/Sistema, mas não vincula a identidade ao fotógrafo. Esta change substitui aquele comportamento para a jornada SaaS: a paleta passa a pertencer ao tenant; modo permanece preferência individual no navegador. Os artefatos antigos e a worktree original permanecem intactos; sua reconciliação/supersessão ocorrerá somente nesta change.

## Decisions

1. Usar uma enumeração versionada de dez palettes estáveis: `neutral`, `ruby`, `green`, `earth`, `blue`, `pink`, `sun`, `ocean`, `violet`, `amber`. A enumeração e tokens são aprovados pelo servidor; cores arbitrárias não são aceitas.
2. A persistência proprietária será a linha `BrandingSettings` já tenant-scoped, em vez de criar outra tabela: adicionar `appearance_palette` com default `neutral` e constraint enum por migration aditiva. A linha já contém marca/textos pertencentes ao fotógrafo e é acessada por `branding_settings` após validar tenant ativo.
3. O fotógrafo grava por `PATCH /admin/branding/appearance`, autenticado por `directory_tenant_id`, que exige uma única associação administrativa ativa ao tenant da sessão. O endpoint aceita somente o enum, registra auditoria e não aceita tenant ID do corpo. Escritas de outro tenant falham fechadas.
4. A leitura usa o contrato público existente `GET /branding`: `branding_context` resolve o fotógrafo pela capability válida de galeria, pelo tenant da sessão administrativa ou, para sessão de cliente, por `client_tenant_id`. O payload serializa `appearance_palette` após nova allowlist e conserva somente os campos de marca já públicos; sem configuração ou contexto válido usa `neutral`. Não expõe IDs internos, contatos privados ou permite enumerar tenants.
5. O modo Claro/Escuro é local por navegador para fotógrafo e cliente. Cliente não recebe controle para trocar paleta. Bootstrap deve aplicar palette+mode sem flash indevido quando o tenant está conhecido; em páginas públicas, aplicar depois de carregar o contrato da galeria.
6. Criar tokens semânticos por paleta/modo para superfície, texto principal/secundário, borda, ação, foco, estados e seleção. A legibilidade vale para todo texto e controle da interface afetado pelos tokens: títulos, texto auxiliar, estados de sucesso/aviso/erro/informação, texto em campos e botões, controles desabilitados, cartões e diálogos. Calcular os pares usados em cada superfície; texto desabilitado não perde legibilidade por opacidade. Texto sobre fotografia usa um scrim contrastante, sem alterar pixels da mídia. Ajustar matizes de referência quando necessário para contraste.
7. Modal mobile-first, acessível por teclado/leitor de tela, preview claro/escuro por cartão, seleção anunciada semanticamente, confirmação/estado de salvamento e estado de erro recuperável. Não depender apenas da cor para indicar a paleta escolhida.
8. A UI antiga de seleção local de acabamento é substituída; preferências `silver/blue/wine` já salvas resolvem para `neutral` na migração de UI e não sobrepõem a paleta do servidor. O modo continua sendo preferência local explícita `light` ou `dark`. Pela decisão do proprietário, a ausência de preferência usa `light` e o valor legado `system` é ignorado, sem acompanhar `prefers-color-scheme`; a chave existente não é apagada por essa compatibilidade.
9. Para impedir um flash antes que o shell autenticado apareça, o layout raiz de servidor consulta `GET /branding` no `API_ORIGIN` configurado quando a requisição contém Cookie, encaminhando esse cabeçalho sem registrá-lo nem devolvê-lo ao browser. A resposta usa `no-store`, timeout curto e é reduzida à enumeração aprovada; apenas esse valor validado entra em um bootstrap inline no `<head>`, depois do `themeBootstrap` e antes do `SessionBoundary` cliente. Não usar localStorage/sessionStorage como cache de paleta nem expor identificador tenant. Se a API falhar, o bootstrap é omitido e a leitura autorizada cliente permanece como fallback. Páginas públicas acessadas por capability na URL continuam aplicando a paleta após a leitura validada do contrato da galeria, sem cache de capability ou identidade de tenant.
10. O `SessionBoundary` cliente global oculta os layouts aninhados até verificar a sessão; por isso o bootstrap não pode depender desses layouts. A árvore do Next não fornece pathname público ao layout raiz e não se deve usar cabeçalhos internos não documentados para decidir a rota. O bootstrap é avaliado no layout raiz para requisições com Cookie, inclusive em rotas não autenticadas com cookie residual. Essa escolha mantém o gate de sessão e torna as páginas renderizadas sob o layout raiz dinâmicas, sem alterar autorização ou compartilhar paleta entre sessões.

## Risks / Trade-offs

- As paletas afetam todos os shells e componentes; usar matriz automatizada dos pares de tokens e revisão visual nos caminhos painel/galeria.
- A garantia de legibilidade não pode depender só da cor nem ser enfraquecida por estados desabilitados ou por texto sobre imagem; a revisão deve incluir texto secundário e estados além do texto principal.
- A resposta pública passa a carregar um dado de aparência do tenant. A serialização precisa ser allowlisted e isolada pela galeria autorizada.
- Fallback `neutral` preserva leitura e disponibilidade durante incompatibilidade entre versões; a UI informa erro ao fotógrafo se a gravação falhar.
- A leitura de headers no layout raiz torna as rotas dinâmicas no Next. A consulta à API ocorre somente quando existe Cookie, sem cache e com timeout curto; medir o impacto de latência no preflight de release.

## Migration Plan

Deploy aditivo com default `neutral`; leitura entende valor ausente como `neutral`; backend valida enum; frontend respeita paleta do tenant. Rollback de código preserva a coluna/dado sem alteração. Nenhuma migration destrutiva.

Integração de 04/12/2026: a B1 publicada termina em `20261201_0133`. A candidata usa uma única revisão aditiva `20261204_0134` sobre esse head, sem importar o ramo histórico `20261128_appearance_palette` da fonte. A cadeia protegida B1 0127–0133 permanece fechada e inalterada; sua recusa de outro head é preservada. A nova revisão e a UI ainda dependem de canal/plano e autorização operacional próprios. Antes de declarar a composição validada, ensaiar localmente schema 0134 e recuperação seletiva com A/B sintéticos; somente o reconhecimento da revisão 0134 com as mesmas três relações suplementares conhecidas pode ser ampliado após essa prova.

## Inspeção inicial

- `BrandingSettings` já é uma tabela por tenant com endpoint autenticado de leitura/escrita de branding e contrato público `GET /branding`; não existia campo persistido de aparência nem preferência de marca tenant-scoped.
- O modo Claro/Escuro já era local via `pick-your-pic-theme`; acabamentos `silver`, `blue` e `wine` também eram locais e serão ignorados pela nova interface, sem migrar nem apagar dados do navegador.
- A migration desta change foi criada sobre a revisão `20261113_0126`, cabeça observada na worktree-base. A PR de backup (#443) pode inserir revisões posteriores na cadeia; na integração das PRs, reconciliar as cabeças com migration de merge aditiva antes de publicar, sem rebase/force-push das worktrees existentes.
