# Integração do Stitch à B1 publicada

## Context

Em 04/12/2026, o proprietário pediu unir a UI baseada no Google Stitch ao backend recém-publicado pela B1 e testar a partir da nova UI. A fonte visual é a PR #458, SHA `56488485a4ccf8f8d24eed50ce934a7fab147fc4`, ainda draft e aberta; inclui as changes `refresh-photographer-overview`, `refresh-platform-owner-console` e `refresh-owner-credit-operations`. A publicação B1 comprovada é `dc3806c2c62e12ae3a4b2d02754639d3ed501efc`, run `47443911200`, schema `20261201_0133`.

A worktree de continuação parte de `4056661583d3efce00e83a470a16fe1ec1717262`, com árvore versionada idêntica à B1. Os três arquivos locais de fechamento em `add-protected-global-postgresql-backup-release` SHALL permanecer fora dos commits desta integração. A worktree de origem `D:/pyp-stitch-overview`, seu `next-env.d.ts` e os artefatos locais de aparência MUST permanecer preservados.

## Decisions

- Aplicar a direção visual já especificada nas três changes, reconciliando a divergência pela base comum `ad2e7ec171657862b6293be5260c912c47a5c815`; não substituir o frontend corrente pela árvore antiga integral.
- Preservar integralmente os comportamentos posteriores presentes na B1: ledger e ações globais, estados de recibo/desconhecido, carteira finita, filtros financeiros, contagem de uploads, Termos antes do upload e arquivo frio com 30 dias fixos. Usar testes atuais para proteger esses contratos.
- Não alterar backend, schema, credenciais, flags, worker ou scheduler nesta integração visual. A seleção de Tenant não tem formulário na UI atual; não criar esse fluxo por inferência desta integração.
- A prévia SHALL ser local, identificada como fixture e usar somente respostas sintéticas. Nenhum estado fixture SHALL ser evidência de dispatch, callback, backup, cobrança ou restauração operacional.
- A publicação futura SHALL usar canal compatível com o estado B1 atual. O canal API/web convencional ainda fixa schema `20261113_0126`; não afrouxar esse gate nem republicar B1 por suposição. Inventário, revisão, CI do SHA integrado e plano de impacto próprio precedem a publicação.

## Tasks

- [ ] I.1 Compor localmente a PR #458 sobre a árvore B1, reconciliar conflitos e preservar os contratos atuais e os arquivos alheios.
- [ ] I.2 Validar testes de UI afetados, ledger de backup e arquivo frio, lint, typecheck, build e OpenSpec; revisar diff, escopo e segredos.
- [ ] I.3 Preparar prévia navegável da composição com fixtures, conferir Plataforma e Créditos e registrar limites de operação real.
- [ ] I.4 Produzir commit/branch revisáveis somente da integração e enviar após gates locais; aguardar CI sem polling enquanto for a única pendência.
- [ ] I.5 Após CI/revisão, inventário e autorização aplicável, publicar pelo caminho compatível e verificar as telas autenticadas. Não declarar pronto nem publicar pelo canal com schema incompatível.

## Recovery dependencies

A task 3.7c continua aberta. Inventário somente leitura de 04/12/2026 confirmou os nove serviços B1 saudáveis, uma imagem `backup-worker` do SHA publicado, diretório protegido `0700` e os três arquivos globais `0600`, sem ler conteúdo secreto ou linhas do banco. `selective-ledger-dsn` está ausente; API/worker não têm IDs GitHub App nem mount da chave e mantêm scheduler/dispatch seletivo desativados.

Reutilizar o restore global `46916820161` (snapshot `dcedf211…`, schema `0126`, cleanup verificado) e a prova sintética anterior de A recuperado/B preservado como evidências de seus escopos. O seletor atual compara assinaturas completas de schema e não migra automaticamente o snapshot `0126` para a origem corrente `0133`. O launcher protegido lê a origem fixa `markina-gallery/db`; um ensaio puramente sintético não pode ser presumido nessa origem. Configuração, origem/snapshot compatíveis, capacidade/inventário e autorização seguem gates reais, sem dispatch nesta preparação.

## Validation

Antes da integração, a UI B1 anterior foi aberta localmente com fixtures: Console registra apenas intenção; arquivo frio solicita pasta/ciclo inteiro, mostra 2/4 arquivos, reserva 5 créditos, lança débito fixture no sucesso, libera em falha e mantém reserva em incerteza. Esses estados não são operações reais. Vitest focado: 39 testes aprovados em três módulos. Backend sintético com `DATABASE_URL=sqlite://`: 67 testes aprovados nos módulos de inventário, execução seletiva, recibo, dispatch, callback e handoff. Os resultados anteriores não substituem as validações da composição após os conflitos.

A alteração documental inicial importa somente os artefatos versionados do SHA fonte e este plano. Não há código elegível para refatorar nessa etapa; revisão incremental será restrita aos consumidores alterados na composição.
