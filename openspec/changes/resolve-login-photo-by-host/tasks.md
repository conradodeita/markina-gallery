## 1. Correção e validação

- [x] 1.1 Reproduzir a ausência de foto na origem pública da conta legada e corrigir a seleção nos dois endpoints. Em produção, consulta somente leitura confirmou referência válida e arquivo presente, origem HTTPS configurada e uma conta ativa sem hostname próprio. O endpoint anônimo entregava `login_photo_url: null`. Dois testes reproduziram esse resultado antes da alteração.
- [x] 1.2 Verificar isolamento, ausência de cache, contextos de sessão/convite, lint e OpenSpec. Vinte testes do resolver e da marca passaram em PostgreSQL sintético, incluindo substituição da foto, hosts canônicos distintos, origem ambígua, host reservado e convite inválido. Ruff e OpenSpec strict aprovados. Revisão do diff limitada aos dois endpoints, sem refatoração fora do escopo.

## Workflow follow-up

- Em 08/12/2026, o proprietário autorizou finalizar este hotfix e solicitou conferir a main e o servidor para evitar regressões. Preservar a foto gravada e o schema 0135. Ver `publication.md`.

## 2. Integração e publicação

- [x] 2.1 Reconciliar o PR #524 com a main atual, validar novamente os contratos de marca/host em PostgreSQL sintético e confirmar que os componentes protegidos continuam iguais à main. Merge local `3d3fb923`; 32 testes de marca/host e três casos JPEG/MPO passaram em PostgreSQL sintético. Ruff, OpenSpec strict e diff aprovados.
- [x] 2.2 Integrar o PR com CI aprovada, obter CI push/main e construir o par ARM64 da revisão integrada pelo workflow existente. PR #524 integrado em `b24e76e0`; CI #1761/run 48150234389 e build ARM64 48155314914 aprovados.
- [x] 2.3 Apresentar o inventário e o plano, importar os artefatos e executar o perfil protegido `api-web` no schema 0135 com o fingerprint do inventário. Stage 48155783572 e inventário 48156515168 aprovados; publicação 48157032539 retornou `published_verified`, 84 peers preservados e schema 0135. Gates humanos do environment foram respeitados.
- [x] 2.4 Verificar foto pública, privacidade/cache, saúde/schema e preservação do worker RawTherapee 5.13, seus limites e serviços fora da troca; registrar recibos e limitações. HTTP anônimo 200 com hash original da foto e `private, no-store`; convite inválido neutro/404; API e web saudáveis na revisão integrada. Worker original saudável, zero reinícios, mesma imagem, 0,5 CPU e 768 MiB. Recibos, originais retidos e limites da verificação em `publication.md`.
