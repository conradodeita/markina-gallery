# Preparador local de adoção B1 — 01/12/2026

## Escopo autorizado

O proprietário autorizou preparar/testar localmente a adoção protegida dos quatro modelos de workers. Esta implementação é pura, sem SSH, Docker real, gravação de modelos privados, mudança de Env/TOTP, deploy ou migration. 6.4 continua bloqueada pelos gates operacionais já registrados; este recorte não declara publicação ou autorização concedida.

A unidade D: anterior não está disponível nesta sessão. A referência local/remota `codex/b1-writer-reconciliation-20261201` foi revalidada em `2ae1127d252649ea3536abc1c37462338212fee4`; nenhuma limpeza/repair/remapeamento foi executado. A nova worktree isolada é `C:/codex-data/worktrees/b1-model-adoption-local-20261201`, branch `codex/b1-model-adoption-local-20261201`, criada desse commit. O checkout raiz sujo e seus arquivos não foram alterados. Origin/main permaneceu `64f58dd6d1f4644c6d44d6932a8b08ad22707f68` na revalidação remota.

## Implementação e refatoração proporcional

- A tradução inspect→Compose existente foi extraída para `_adoption_document_fields`. A entrada pública `adoption_document` mantém serviços api/web e projeto original; a prova/CLI/allowlist mutável API/web não foi ampliada.
- A nova entrada `prepare_writer_model_adoption` fica no módulo B1 existente. Exige writer permitido, projeto/IDs exatos, imagem correspondente, fingerprint prévio de Config/HostConfig/Mounts/NetworkSettings e estado Running/healthy. Não usa logs/horários voláteis de health no fingerprint.
- O documento é proposto a partir do runtime suportado, preservando TOTP, versão, labels, hostname/cgroup, mounts/redes e políticas, com a prova semântica existente. Campo desconhecido, drift ou dado malformado resulta em recusa com código constante, sem retornar valores sensíveis.
- O payload privado permanece em memória e é omitido do repr padrão. Documento e resumo são entregues por cópias defensivas. O resumo indica review_required, Compose pendente e instalação não realizada. Isso é prevenção de exposição acidental, não um cofre: o chamador futuro deve conservar o payload no host e nunca serializar/logar o documento privado.
- Os pins de Git blob do bridge→executor→wrapper foram recalculados após a extração; nenhuma cópia implantada foi instalada/alterada.
- Reutilizados tradutor, prova, fingerprint e guardas existentes; não criada uma segunda engine/CLI/adaptador mutável. Nenhuma limpeza fora da área afetada foi necessária.

## Evidência de validação

Python: `C:/codex-data/venvs/pickyourpic-saas-74f613/Scripts/python.exe`. Fixtures exclusivamente sintéticas, incluindo sentinela de segredo sem credencial real. `PYTHONPATH=scripts` apenas no processo de teste.

Comando final:

```text
python -m pytest -q scripts/test_global_postgresql_backup_adoption.py scripts/test_global_postgresql_backup_runtime.py scripts/test_production_app_runtime_adoption.py scripts/test_production_app_compose_bridge.py scripts/test_production_app_artifact_ssh_wrapper.py scripts/test_production_app_preflight_support.py --tb=short
```

Resultado: **187 passed, 20 skipped, 191 subtests passed**, 7,51 s. Os 31 casos novos protegem os seis papéis B1, preservação do payload/políticas, projeto derivado explícito, cópias defensivas/resumo sem sentinela, pins, drift nas quatro superfícies do fingerprint, saúde/Running, campos desconhecidos/malformados e isolamento do canal API/web. Nenhum processo externo é permitido no teste da preparação pura. Os casos não executados dependem de Linux/root ou ambiente específico; não equivalem a validação de filesystem privado no Windows.

Ruff passou nos três arquivos Python afetados com `backend/pyproject.toml`. OpenSpec estrito passou antes do código e será repetido no fechamento. `git diff --check` passou. As referências antigas aos dois pins não permaneceram em scripts/workflows. O comando inicial de ampliação da suíte digitou um nome de teste inexistente e não coletou casos; corrigido para test_production_app_preflight_support.py, sem contar a tentativa como aprovação. Importação fora da ordem foi corrigida antes da execução final.

Os testes novos foram incluídos no passo de contratos locais B1 existente em ci.yml, para não depender apenas da execução Windows. `bash -n` passou nos dois scripts de shell alterados somente por pins; Gitleaks staged não encontrou segredos. Não se alteraram jobs operacionais ou gates de aprovação.

Sem alterações frontend, banco, dependências ou conteúdo de shell além dos pins; builds frontend e suites de dados não foram repetidos por não cobrirem a alteração. Revisão de diff/segredos e eventual CI devem usar o SHA candidato exato, sem presumir que a CI da base valida este diff.

## Gate CI da candidata

PR https://github.com/conradodeita/markina-gallery/pull/470, HEAD `d81d303e735ca3a4280b31dd8192daa77a0862fe`, run https://github.com/conradodeita/markina-gallery/actions/runs/46739331845: completed/success, conferido em 01/12/2026 após a retomada da interrupção e mais de 20 minutos do push. Os quatro shards backend, frontend, backend-quality, runtime-images AMD64/ARM64, ci-scope, OpenSpec, Gitleaks e demais checks aplicáveis passaram; operações de produção permaneceram skipped. A candidata foi retirada de draft para revisão. Este registro e a marcação de 9.3 são notas locais posteriores ao CI para não alterar o HEAD aprovado; incorporar no próximo passo autorizado. Merge #470 não foi autorizado nem realizado nesta etapa.

## Integração autorizada da candidata

Em 01/12/2026 o proprietário autorizou o merge da PR #470. Antes da operação, HEAD d81d303e735ca3a4280b31dd8192daa77a0862fe, base 64f58dd6d1f4644c6d44d6932a8b08ad22707f68, PR pronta/MERGEABLE/CLEAN, nenhum check pendente ou com falha. Merge realizado com match-head-commit e sem exclusão da branch: `541525d142675f88e8a3deec2fe08bbfcb5c5533`, mergedAt `2026-12-01T21:04:54Z`. Resultado MERGED e origin/main foram reconfirmados. As notas pós-CI foram preservadas na branch de fechamento, sem alterar a candidata revisada ou descartar arquivos.

O CI pós-merge da main é um gate separado; primeira consulta somente após 20 minutos, seguida de intervalos de cinco minutos se necessário. Não houve aplicação de modelos, alterações de Env/TOTP, Docker/SSH no servidor, migration ou deploy. As tasks locais 9.1–9.3 estão concluídas; 6.4 continua aberta.

Confirmação pós-merge: https://github.com/conradodeita/markina-gallery/actions/runs/46744876194 concluiu completed/success no SHA `541525d142675f88e8a3deec2fe08bbfcb5c5533`, sem jobs pendentes ou com falha. A primeira consulta após 20 minutos retornou queued; em 01/12 às 18:26 BRT o proprietário informou verde e a nova consulta antecipada confirmou o resultado. O intervalo de cinco minutos só foi antecipado por essa informação nova. A integração do preparador está concluída, sem promover qualquer gate de operação no servidor.

## Limites e continuidade

O preparador não resolve Compose nem escreve modelos privados e não tem CLI operacional. O próximo estágio no host deverá resolver e reprovar o documento, conferir fingerprint atual, revisão humana, identidade/destino privados e autorização antes de qualquer gravação. Drenagem/quiescência, compatibilidade/schema, backup recuperável/custódia e gates B1 continuam abertos. Não usar review_required como aprovação de adoção ou mutação. A decisão do proprietário finite continua obrigatória e não é alterada por este trabalho.
