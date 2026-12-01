# Revisão do candidato de integração da #443 — 01/12/2026

## Identidade e escopo

- Branch de preparação: `codex/pr443-main-integration-20261201`.
- Worktree própria: `D:/pyp-pr443-main-integration-20261201`.
- HEAD publicado da #443: `77cef84d1e16342fe728d49cb0475275763cb020`, CI aprovada no run `46563900643`.
- Main obtida por fetch: `ad2e7ec171657862b6293be5260c912c47a5c815`.
- Árvore combinada calculada por Git: `d1b1c5ae14f6f58a3e875293b665aac454405367`. O index da worktree foi comparado a essa árvore antes deste documento; igualdade confirmada. São 43 paths, +559/-146, em relação ao HEAD da #443.
- Não houve conflito textual. Os quatro paths com alterações nas duas linhas foram conferidos: entrada da API, teste do Console, suporte de preflight e seus testes. A composição mantém a seleção/recibo PostgreSQL e incorpora prazo frio fixo, preservação de pedidos antigos, correções de inventário/recibos e Next.js da main. Nenhuma migration nova ou segredo é introduzido por essa composição.

## Estado Git preservado

A primeira tentativa de operação seguinte ocorreu antes de terminar git worktree add e foi recusada pelo index.lock ativo. A criação terminou normalmente. A worktree ficou limpa antes da preparação. Não foi removido lock nem alterado trabalho anterior.

O candidato foi materializado por diff binário e git apply --index na worktree nova; não foi criado commit de merge, MERGE_HEAD ou push. Os 43 paths staged representam somente a composição calculada. Este documento é adicional e deverá integrar o commit autorizado. O checkout raiz, A, B e a base D anterior permanecem preservados. A branch remota da #443 permanece em 77cef84d.

## Evidência local da composição

- Console, status, callback OIDC e recibo seletivo: **70 passed**, 218,97 s; quatro módulos backend, ambiente existente de dependências do projeto. A tentativa anterior com Python global falhou na coleta por ausência de mercadopago; não foi tratada como falha de produto nem foi necessário instalar dependências.
- Créditos/prazo frio: **3 passed, 9 deselected**. Novos pedidos recusam duração curta, replay legado preserva duração e débito é único após restore verificado.
- Suporte protegido: **97 testes, OK, 3 skips**; GIT_CONFIG_COUNT=0 somente no processo de teste para evitar configuração Git herdada incompleta, sem alterar configuração persistente.
- Handoff recovery: **17 testes, OK, 11 skips** dependentes do ambiente; não comprova runtime Linux/produção.
- Ruff **0.17.6** nos quatro paths compartilhados passou. Workflow do suporte válido, OpenSpec estrito válido, diff staged sem erros de whitespace.
- Não foram repetidas provas PostgreSQL/Restic/Rclone reais nem builds já aprovados cujas premissas não mudaram. A CI do SHA integrado ainda é obrigatória; os testes locais e a CI de 77cef84d não a substituem.

## Gate seguinte

Em 01/12/2026 o proprietário autorizou explicitamente incorporar main à branch da #443 e publicar a atualização. Antes da publicação, HEAD local, HEAD remoto da PR e main remota foram revalidados nos SHAs acima, e a árvore preparada permaneceu idêntica. O commit terá como pais 77cef84d e ad2e7ec1, acrescido somente deste registro. A autorização não abrange merge da PR em main, provisionamento, migrations ou produção.

AGENTS.md distingue autorização de commit/push de autorização de merge: “Esta autorização não permite merge, deploy, migration, escrita em produção”. Solicitar autorização específica para incorporar main à branch da #443, registrar a ancestralidade dos dois pais e publicar atualização fast-forward da PR. Isso não autoriza mesclar a PR em main ou operação em produção.

Após autorização, revalidar os dois SHAs e a árvore; incluir este registro, produzir o commit de integração e acompanhar CI no SHA exato. Conforme preferência do proprietário, primeira consulta em aproximadamente 20 minutos e posteriores em intervalos de 5 minutos, sem polling frequente.

A task 3.7c permanece aberta: falta uma entrega operacional de ensaio pelo canal protegido, sujeita à integração/revisão e aos gates descritos em selective-recovery-operational-preflight.md. Custódia, inventário completo, credenciais, capacidade e demais tasks abertas da change não são declarados concluídos por esta preparação.

## Revisão pré-merge autorizada

O proprietário autorizou prosseguir autonomamente até o merge em main, sujeito à revisão final e CI do SHA exato, sem deploy ou ativação. Uma revisão independente somente leitura identificou um achado P2: envelope autenticado outcome=unknown tardio invalidava recibo seletivo já confirmado, contrariando o design. Nos demais limites examinados não apontou outro bloqueador concreto; isso não encerra gates operacionais.

A regressão foi reproduzida antes da correção (1 failed, 12 deselected). O callback passa a reutilizar a projeção local que verifica integridade, vínculo e estado do recibo antes de preservar sucesso; o caminho de recibo conflitante continua invalidando a operação. Após a correção: **22 passed** em callback/recibo seletivo; Ruff 0.17.6 e diff check passaram. A delta spec explicita o cenário já previsto no design. Nova CI do SHA publicado continua obrigatória antes de merge; a consulta respeita 20 minutos do novo push e depois intervalos de 5 minutos.
