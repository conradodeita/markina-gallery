# Evidências — 07/12/2026

## Escopo e continuidade

Base main revalidada por `git ls-remote`: `5aa169b37ed8c6bbcfcd96064c150c9ee27fe2a4`.
Fonte de produto candidata permanece essa revisão do PR #517; só quatro arquivos
frontend diferem de `c20d1b32` nas árvores frontend/backend/docker. Não repetir
testes de produto já aprovados no PR #517; CI de suporte continua obrigatória.
Checkout raiz e worktrees anteriores não foram alterados por esta change.

## Testes operacionais locais

- `python -m unittest scripts.test_web_only_release_contract -v`: seis contratos
  sintéticos aprovados (fonte/ARM64/tag/hash/traversal/manifesto).
- Ruff com `--target-version py310` nos novos scripts/testes e primitiva alterada:
  aprovado. Python 3.10 é a versão do bootstrap no host.
- Execução Linux isolada `python:3.13-slim-bookworm`, rede desabilitada, workspace e
  dependências somente leitura, sem socket Docker: 41 testes aprovados e 30
  subtests nos contratos web e testes existentes de Docker/journal/aprovação da
  carteira. Cobre troca/recuperação do mesmo ID, preservação dos marcadores,
  recusa de API, nome ocupado, falha de saúde, drift de peers, título/run de
  aprovação errado, criação com ID incerto, inventário sem lock/estado e drift
  antes de journal/stop. YAML/manual/permissões/environment e `bash -n` aprovados.
- `openspec validate enable-protected-web-only-release-0134 --strict`: aprovado.
- `git diff --check`: aprovado.
- Checkpoint final de integração operacional: **66 testes aprovados e 30 subtests**,
  cobrindo todos os testes `test_owner_wallet_*.py` e `test_web_only_release*.py`,
  sem repetir suítes backend/frontend do produto. Política existente executada
  por `python scripts/test_production_release_workflow_policy.py`: aprovada no
  Windows com Git disponível. A primeira tentativa no contêiner mínimo não pôde
  executar essa política por ausência de Git; os testes Python nesse contêiner
  passaram. Classificador continua protegido (`arquivo_fora_do_escopo`), sem
  habilitar deploy automático.
- O checkpoint final inclui importação verificada de pacote e recusa de corrupção
  antes de qualquer `docker load`; preparação exige reserva de disco antes de
  receber o arquivo, preservando contêineres. Ruff e revisão de diff aprovados;
  Gitleaks staged sem vazamentos. Alterações limitadas à change operacional.

## Produção — somente observação

SSH confirmou web/API running/healthy, identidades preservadas:

- Web: ID `12585d159b423efbef4af2fe226a244d440a102f6bd28fc9bb72ce10028fd987`,
  imagem `sha256:3736dc41facde28a763f2d027fad92a43eb58e2ebdb78f2e8b35060097dfbeb3`.
- API: ID `319648397ac448d104edae0e6d75d8eed8bc4d342a859837b531da73cce53715`,
  imagem `sha256:9d3fc8d00c37382dd401ea9747325f892d39618628942f8b938ca4dd50ee5545`.

Nenhum serviço foi alterado; não houve carga de imagem, escrita de estado,
consulta SQL, acesso a fotos ou sessão de cliente, nem deploy nesta validação.
Inventário atual/fingerprint de publicação só é válido após build/stage do novo
canal integrado com CI verde e revisão protegida production.

## Refatoração contínua

Reutilizadas modelagem, comparação semântica, lock e journal existentes. Mudança
na primitiva limitada ao parâmetro opcional do marcador e projeção do marcador
anterior; comportamento padrão da carteira mantém testes existentes. Sem limpeza
ou refactor de outros canais. O adaptador bloqueia papel diferente de web.

## Pendências verificáveis

CI do novo suporte, revisão/integração do PR, CI main, build ARM64, stage protegido,
inventário/fingerprint atual, publicação e smoke continuam pendentes. As aprovações
dos environments não são substituídas pelo pedido de execução neste chat.

## Integração — 07/12/2026

CI PR `47791432774` confirmada como `completed/success` no SHA exato
`38b1f3044befaae579117635280f30c94fe9d9fc`. Main anterior revalidada em
`5aa169b37ed8c6bbcfcd96064c150c9ee27fe2a4`, PR #518 sem conflitos e checks
concluídos. PR integrado por merge normal em
`4cef2186cbe361de0266ad67171b87c96c390f3c`, às 07:04 de Brasília.
Nenhum serviço alterado. Aguardar CI push/main do novo SHA antes do build/stage;
o proprietário trará o resultado, sem monitoramento repetitivo neste chat.

## Correção da identidade de projeto — 07/12/2026

Run de inventário `47801897299` falhou com recusa antes de produzir plano ou
trocar serviços. Log também trouxe erros de auto-GC Git sobre worktrees antigas;
não atribuir a causa a esses erros nem alterar permissões: o diagnóstico isolou
o gate `web_only_web_unhealthy` em `observe_web`, causado por exigir label de
projeto `markina-gallery`. A identidade efetiva, saudável e sem restarts é
`markina-gallery-app-54decb99848c77d4f55ccf3908da45a8`, admitida pela ponte atual.

Diagnóstico SSH executou apenas leitura/modelagem do suporte integrado em
`4cef2186`: ancestralidade/escopo da fonte, modelo Compose, HTTP, lifecycle e
projeção dos peers passaram. Sem SQL, dados de clientes, correção de permissões,
reinício/reload, troca de contêiner ou alteração de configuração.

Teste sintético do contrato real de observação: legado passa e projeto gerado
falha antes da correção com o mesmo erro. Após corrigir o gate, **35 testes e
30 subtests aprovados**, incluindo projetos terceiros/malformados e papel API
recusados antes do acesso à imagem/modelo. Fixture e expectativas derivadas da
identidade/contrato da ponte; somente fronteiras Docker/Git/HTTP mockadas.
Configuração observada, inclusive label original, permanece vinculada ao
fingerprint. Ruff Python 3.10 aprovado. Não modificar produto ou outros canais.
CI da correção e repetição do inventário protegido permanecem pendentes.
