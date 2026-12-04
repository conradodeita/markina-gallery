# Validação da correção Engine LANG

Run47355678451 recusou worker criado cujo Config.Env contém LANG bare. API/web candidatas chegaram saudáveis. Recuperação autorizada comprovou recovered_verified, sete originais saudáveis, HTTP200 e schema0133 preservado; três candidatos ficaram preservados parados. Nenhum backup/migration novo.

Correção mantém snapshot bruto e normaliza cópia somente quando publication_environment autoriza unset. Dez regressões cobrem ambos workers, duplicatas, valor inesperado e outra variável bare. Suite do programa:45passed em Linux ARM64 local isolado, sem rede/socket; imagem local markina-gallery-api:latest. Observação/modelos:74passed. Ruff e OpenSpec strict aprovados.

Inventário passou a reconhecer candidato nunca iniciado apenas mediante snapshot explícito: nome de falha B1, revisão identificada, zero PID/restart/exit, timestamps zerados e estado created. Qualquer início/drift ou candidato desconhecido recusa. Não inicia nem exclui candidato.

Pendente operacional: produzir inventário privado atualizado dos candidatos API/worker preservados e conferir próxima preparação com esse contexto. Web preservada permanece peer estrito não escritor. Não repetir o programa recusado. Task32.2 permanece aberta até reconciliação real;32.3 depende CI e preparação. Produção continua nos originais.

## Correção HTTP após run47399684504
Metadata real da imagem:FastAPI0.165.1/OpenTelemetryAPI1.46.0/Starlette1.10.0. Ambiente isolado local reproduziu TypeError get_logger no GET/health. Mantendo FastAPI e substituindo somente API por1.44.0, TestClient retornou200. Smoke adicional com Uvicorn0.49.0 e socket127.0.0.1/porta efêmera respondeu200 e JSON esperado, encerrando servidor ao final. pip check sem incompatibilidades; OpenSpec strict/diff-check aprovados. Pin FastAPI0.165.1 e API1.44.0 impede nova deriva desse par. Ainda exige CI/imagem real antes de publicação; não equivale a validação do app completo com banco produção.

CI47404000005 recusou teste que exigia substring fastapi>=, incompatível com pin aprovado. Ajuste aceita declaração versionada explícita sem exigir operador aberto; preserva testes de inventário/monitoramento. Path do teste incluído explicitamente na allowlist B1 para manifesto futuro.

## Continuidade histórica após pins HTTP

Ensaio47420835926 validated/cleanupverified/schema0133. Dry-run4455b87c passou; apply de preparação recusou ANTES da gravação, no caller _authenticate_expansion:requirements difere do histórico4241b817. Não houve deploy/migration nem programa novo gravado. Recibo local de sucesso não foi criado. Unit de manutenção preparada preservada.

Contrato local reconhece somente substituição exata de fastapi>=0.115 pelo pin0.165.1 e API1.44.0/comentário, com demais bytes idênticos. Backup code/lock/Dockerfile/smoke e migrations continuam idênticos. Restore admite esse delta somente depois de expansão histórica autenticada no mesmo SHA; caminho inicial permanece estrito. Regressões recusam outro pin, dependência adicional e alteração em cada ferramenta; falha de revisão/migration não estabelece autorização. Comparação com árvores reais4241b817/4455b87c passou somente no modo de continuidade.

64testes focados Windows,67testes caller/wrapper em Linux ARM64 local isolado sem rede/socket, mais12casos focados da marcação autenticada passaram. Ruff/OpenSpec strict/diffcheck aprovados. Pin do caller d885b1311e7d8294153b8e30a01c68ebccc7ba52 somente no wrapper versionado; NÃO instalado no host. Próximo passo CI/integração, novo pacote e wrapper restrito com recibo/rollback; manter smoke HTTP na imagem final. Não repetir publicação recusada. Evidências operacionais preexistentes em validation/maintenance permanecem fora deste commit.

### Ordem das provas na publicação

Ensaio 47431982633 e dry-run da main 086a9336 aprovados. A gravação do programa recusou, antes de efeitos, na comparação legada do operador local para os blobs de restore. O teste da entrada protegida também reproduziu quatro falhas na ordem anterior, que tentava validar restore antes de autenticar expansão. Executor agora autentica compatibilidade, expansão quando aplicável e restore, antes de qualquer efeito. Sete testes de continuidade, preflight e fase de dados passaram em Linux ARM64 local isolado, sem rede/socket. Ruff, OpenSpec strict e diff-check passaram. Operador local para a próxima revisão preparado com o comparador restrito e dependente de expansão autenticada; falta novo SHA/CI e preflight real.
