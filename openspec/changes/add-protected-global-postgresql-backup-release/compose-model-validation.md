# Resolução local de modelos B1 — 01/12/2026

## Escopo

Continuação autorizada da preparação local integrada na PR #470/main 541525d1. Branch codex/b1-compose-model-validation-20261201 na worktree C:/codex-data/worktrees/b1-model-adoption-local-20261201, a partir de 6ef4aee8 (fechamento documental da integração). Preservados os demais checkouts, arquivos e branches. Usada a skill openspec-apply-change na change existente, com contrato/delta/tasks antes do código. Sem SSH, leitura de configuração real, escrita de modelos privados, daemon Docker, recursos de terceiros ou deploy/migration.

## Contrato implementado

`resolve_writer_model_adoption` recebe proposta privada, inspect atual e fronteira explícita de resolução. Revalida pins/fingerprint/saúde e proposta antes e depois da fronteira; exige exatamente serviço/projeto/imagem vinculados, recursos externos correspondentes e comparação semântica completa. Reutiliza preparador, prova e escape/decodificador existentes, sem segunda engine ou relaxamento das guardas API/web. Não instala modelo e mantém review_required/installation=not_performed.

A fronteira recebe JSON fonte escapado e retorna documento bruto do `compose config --format json`. Erros externos são sanitizados com supressão do contexto para não expor stderr/payload. O caller futuro deverá obter inspect fresco no host e impor lock/revalidação próprios; chamar a função local não comprova que o runtime remoto continua igual.

As únicas normalizações são as já contratadas de valores de dólar e a remoção de ipam vazio emitido pelo Compose para rede externa. Não se aceitam IPAM configurado, rede/volume extra, mudança de nome/external ou top-level desconhecido. O documento privado e resumo continuam com cópias defensivas e repr sanitizado; não são um cofre contra caller que deliberadamente serialize configuração privada.

## Prova e diagnóstico

Compose local 5.7.0. Executado somente config por stdin, com env-file nulo e diretório temporário sintético, sem up/build/pull/create/exec ou consulta ao daemon. Seis casos reais cobrem cada writer (incluindo api/worker), valores sintéticos com `$VAR`, `${VAR:-fallback}` e `$$` no ambiente e labels, além das políticas de hostname/cgroup. A prova roda no passo B1 existente da CI com PYP_RUN_B1_COMPOSE_CONFIG=1, sem criar workflow operacional.

Primeiro roundtrip recusou environment porque config mantém `$$` para serialização. A causa foi delimitada com fixture sintética; reutilizado `_decode_compose_literals`, que já faz parte do resolvedor API/web, sem tratar interpolação perdida como sucesso. A revisão de escopo acrescentou recusa de recursos extras: Compose emite `ipam: {}` em rede externa, confirmado por comparação das duas fixtures; somente esse bloco vazio é normalizado. As tentativas falhas não contam como aprovação.

Regressões cobrem perda de TOTP, alteração de cgroup/hostname/volumes, projeto/imagem/serviço extra/top-level indevido, redes extras/volume não externo, drift antes/durante resolução, falha externa sem sentinela privada no erro e ausência de aprovação/instalação automática.

## Validações e gates

Com PYTHONPATH=scripts e PYP_RUN_B1_COMPOSE_CONFIG=1, executar os seis módulos: test_global_postgresql_backup_adoption.py, test_global_postgresql_backup_runtime.py, test_production_app_runtime_adoption.py, test_production_app_compose_bridge.py, test_production_app_artifact_ssh_wrapper.py e test_production_app_preflight_support.py. Python C:/codex-data/venvs/pickyourpic-saas-74f613/Scripts/python.exe.

O conjunto de políticas CI/classificação aprovou 21 testes. Não alterados bridge ou pins de shell neste recorte; as validações existentes de proveniência permanecem obrigatórias. Sem frontend/banco/dependências alterados, não repetir suites de dados/builds locais sem causa. CI do SHA candidato, OpenSpec, Ruff, diff e segredos compõem o fechamento. Linux/root/private filesystem e prova real no host continuam gates distintos dos testes Windows/sintéticos.

Execução final local dos seis módulos: **207 passed, 20 skipped, 191 subtests passed**, 10,79 s. Inclui 51 casos de preparação/resolução, seis deles com Compose real. Os 20 skips permanecem dependentes de Linux/root ou ambiente específico; não escondem falhas da resolução local. Ruff, OpenSpec strict e diff-check passaram após a última alteração. CI e publicação da candidata ainda pendentes deste registro.

6.4 continua aberta, assim como autorização operacional, instalação dos modelos, drenagem/quiescência, compatibilidade/schema, backup recuperável/custódia e carteira finita. Não habilitar executor mutável por esta evidência. O próximo trabalho permitido é revisar o candidato e suas evidências; merge ou escrita em produção exigem aprovação própria.
