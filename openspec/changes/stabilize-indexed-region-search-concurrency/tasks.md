# Tasks

## 1. Recuperação e concorrência de transações

- [x] 1.1 Reproduzir erro de banco seguido de lease perdido/expirado/cancelado, corrigir a fronteira de recuperação para manter o worker vivo sem alterar claim alheio e validar com regressão que falha antes e passa depois, preservando os testes de interrupção já existentes. Três regressões de clique no loop real falharam antes e passaram depois; recuperação não altera claim substituído/cancelado nem reseta tentativas. Ruff, OpenSpec strict e diff passaram; checkpoint de regressões existentes sem falhas e consolidação da suíte documentados em `validation.md`.
- [x] 1.2 Reproduzir a disputa de locks entre busca e retenção em PostgreSQL sintético, corrigir a ordem comprovada sem afrouxar retenção/autorização e validar cancelamento e finalização concorrentes com barreiras determinísticas. Dois casos falharam antes (deadlock upload, constraint região), passaram após corrigir locks e transição terminal; repetição final 2 passed/19,71 s, regressões de cleanup 2 passed/30,20 s. Ruff e diff aprovados; fronteira e limites em `validation.md`.

## 2. Latência do clique com guardas reais

- [x] 2.1 Medir a comparação completa por região com milhares de fotos/rostos e guardas reais; remover leituras redundantes com trabalho limitado por foto/lote, preservando classificação, snapshot, revogação, fingerprint e autorização na publicação. De 2744 para 504 SQL em 20 fotos/160 rostos; volume 1000 fotos/3000 rostos aprovado (7186 SQL/53,123 s). Guarda fresco sem cache; quatro regressões novas e 38 existentes de latência/região passaram. Medições e limites em `validation.md`.
- [x] 2.2 Validar clientes concorrentes por clique na mesma galeria e isolamento entre tenants, com banco sintético e guardas reais, incluindo falha/expiração de uma consulta sem substituir as demais. PostgreSQL com 8 e 100 clientes em duas contas passou após corrigir a promoção de lock durante publicação. Uma consulta vencida isolada, demais resultados corretos; medições locais e fronteiras em `validation.md`.

## 3. Integração e fechamento local

- [x] 3.1 Executar regressões faciais pertinentes, lint, OpenSpec strict e revisão do diff por segredos, código morto e duplicações; reconciliar documentação com o comportamento realmente validado. Suíte final 63 passed/566,16 s, 38 regressões de latência/região aprovadas, repetição final de escopo/concorrência 6 passed/193,83 s; Ruff, compilação, OpenSpec strict e diff check aprovados. Somente alterações locais, sem merge/deploy.

## Workflow follow-up

- Sincronização de specs e arquivamento somente após revisão humana.
- Publicação futura exige autorização específica, CI e inventário atual do servidor. Não aumentar capacidade, alterar limites ou recuperar o lote anterior neste trabalho.

## 4. Integração e preparação da janela autorizada

- [x] Corrigir a referência de imagem-base do prepare após falha 48287679240: reproduzido FROM image-id como lookup remoto; tag local pinada/validada e plataforma ARM64 explícita passaram em build Docker local com Config/camadas preservados. Contrato de tag ocupada, unittest, Ruff e OpenSpec aprovados; nova CI e execução protegida pendentes.

- [x] 4.1 Rever o diff, registrar a autorização/estado atual e integrar os PRs #536, #537 e #538 com CI verde. A CI da main `394828f7` passou na execução 48319260094. Evidência em `publication.md`.
- [x] 4.2 Preparar e validar localmente o caminho protegido de publicação no schema 0135 para os serviços afetados, com modelos/dependências preservados, inventário, drenagem, rollback e RawTherapee fora da troca. Dez testes Windows e sete operacionais Linux/Python 3.10 aprovados (cobertura combinada dos 12 contratos), prova de clonagem no Docker local, lint/compilação e política de CI aprovados. CI remota e preparo dos candidatos ARM continuam gates de 4.1/4.3; ver `publication.md`. Publicadores históricos incompatíveis preservados.
- [x] 4.3 Publicar após gates e aprovações operacionais, verificar runtime, preservação de vizinhos/RawTherapee e saúde HTTP/schema. Execução 48330555199 encerrou em `published_verified`. Recibos e limites em `publication.md`.
- [x] 4.4 Corrigir a divergência de configuração evidenciada em 48308619265 e validar a preparação anterior à parada, a rejeição de desvios reais e a confirmação de originais já restaurados. Quinze testes passaram no Windows e dez operacionais no Linux/Python 3.10, cobrindo juntos os 17 contratos. Ensaio Docker sintético e OpenSpec strict aprovados. A confirmação protegida 48329709959 registrou `restoration_verified` e o publicador corrigido concluiu a execução 48330555199.
