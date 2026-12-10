# Evidências da preparação

## CI pós-merge confirmada

- [PR #541](https://github.com/conradodeita/markina-gallery/pull/541) integrado em `a5afe4a7c166844be395d167cbe0c8aa18c974d7`; main reconsultada por fetch e ainda nessa revisão durante a preparação.
- [CI push 48435334013](https://github.com/conradodeita/markina-gallery/actions/runs/48435334013): `completed/success` para o SHA exato, com quatro shards de backend, agregado, frontend, OpenSpec, Gitleaks, imagens ARM64/AMD64 e demais checks aplicáveis aprovados.
- Log do job `release-scope` confirmou `release_baseline_sha=492c141cd998efc87ebde1ee81ea9101effb4f7c` e `release_scope=protected`. Jobs de publicação `skipped`, sem deploy automático.
- A árvore integrada do produto corresponde ao head aprovado do PR. Nenhuma fonte, teste de produto, dependência ou migration foi alterada nesta proposta; os resultados válidos do produto são reaproveitados sem repetir suítes longas.

## Limites da evidência de produção

- Consultadas as listas de execuções dos workflows existentes. A publicação facial mais recente listada permanece [48330555199](https://github.com/conradodeita/markina-gallery/actions/runs/48330555199); a publicação do worker RawTherapee mais recente listada permanece [48137256189](https://github.com/conradodeita/markina-gallery/actions/runs/48137256189). Ambas constam como `success`.
- O recibo facial versionado registra schema 0135 e as identidades históricas dos serviços. Isso não comprova schema/imagens/filas atuais do host. Nenhum inventário remoto foi despachado, nenhuma sessão de cliente foi usada e nenhum dado biométrico foi processado.

## Escopo desta preparação

Somente planejamento em branch `codex/plan-tenant-facial-photo-options-0136`, no worktree da tarefa. A regra genérica de parada de escritores e a parada graciosa do worker estão preservadas na spec consolidada; as exceções propostas existem apenas no delta ainda não aprovado. Código operacional não implementado, 0/13 tasks concluídas, sem alterações em produção. Nenhuma limpeza de código funcional é necessária nesta fase documental.

`openspec status --change publish-tenant-facial-photo-options-0136`: quatro artefatos de planejamento completos. `openspec validate publish-tenant-facial-photo-options-0136 --strict`: aprovado. Conteúdo revisado contra a migration aditiva, os dois requisitos consolidados alterados no delta e os recibos históricos; somente os arquivos novos desta proposta fazem parte do diff. A conferência estrutural não representa ensaio de migração/publicação.
