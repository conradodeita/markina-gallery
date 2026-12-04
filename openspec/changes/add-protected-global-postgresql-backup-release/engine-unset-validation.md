# Validação da correção Engine LANG

Run47355678451 recusou worker criado cujo Config.Env contém LANG bare. API/web candidatas chegaram saudáveis. Recuperação autorizada comprovou recovered_verified, sete originais saudáveis, HTTP200 e schema0133 preservado; três candidatos ficaram preservados parados. Nenhum backup/migration novo.

Correção mantém snapshot bruto e normaliza cópia somente quando publication_environment autoriza unset. Dez regressões cobrem ambos workers, duplicatas, valor inesperado e outra variável bare. Suite do programa:45passed em Linux ARM64 local isolado, sem rede/socket; imagem local markina-gallery-api:latest. Observação/modelos:74passed. Ruff e OpenSpec strict aprovados.

Inventário passou a reconhecer candidato nunca iniciado apenas mediante snapshot explícito: nome de falha B1, revisão identificada, zero PID/restart/exit, timestamps zerados e estado created. Qualquer início/drift ou candidato desconhecido recusa. Não inicia nem exclui candidato.

Pendente operacional: produzir inventário privado atualizado dos candidatos API/worker preservados e conferir próxima preparação com esse contexto. Web preservada permanece peer estrito não escritor. Não repetir o programa recusado. Task32.2 permanece aberta até reconciliação real;32.3 depende CI e preparação. Produção continua nos originais.
