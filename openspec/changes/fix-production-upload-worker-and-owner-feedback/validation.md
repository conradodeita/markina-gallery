# Evidências e continuidade — 30/11/2026 (Brasília)

## Escopo e autorização

Hotfix direto autorizado pelo proprietário no documento do pedido. Branch exclusiva `codex/hotfix-upload-owner-20261130`, base `bfe511f850224823254b0fc9f51fa7ff60ecfba0`; sem alterações nas worktrees de desenvolvimento, PRs 441/443 ou integração.

## Diagnóstico observado

- Aba autenticada: lote de 413 arquivos, progresso inicial 12 e posterior 65, lista ilimitada por arquivo; em 65, aviso de espera para o processamento liberar espaço.
- PUT `/api/admin/photo-assets/{id}/source`: primeiro 503 observado às 14:42:49, repetido aproximadamente a cada 15 segundos. Leituras de pasta, processamento e crédito continuaram 200. A captura CDP começou após o início do lote; houve descarte de eventos antigos/cache, portanto não há contagem integral de bytes/requisições desde o início.
- Worker geral: encerrou às 14:15:17 com código 1, `psycopg.errors.DeadlockDetected`, bloqueio de `photo_folder`, sem OOM, restart policy `no`. Container e imagens diferentes da API/web; nenhuma imagem foi presumida equivalente.
- Manifesto protegido `final-web.json` da recuperação ativa vincula web `d9dfa2dae369...` à revisão `bfe511f8...`; imagem criada em 21/11, Next 16.4.2, React 19.3.1, ARM64. Checkout remoto `492c141c...` não foi usado como fonte do hotfix. Worker geral mantém imagem `41694aabf225...`, label de revisão `09d5dfd4...`.
- O componente da revisão web comprovada renderiza todos os itens financeiros em lista, inclusive `unmetered`; não houve erro de saldo observado que explicasse o travamento.

## Recuperação aplicada

Sob lock de release existente, com conferência do estado exited, imagem exata e restart policy anterior, executados somente `docker update --restart=unless-stopped markina-gallery-worker-1` e `docker start markina-gallery-worker-1`. Sem rebuild, migration, edição em container, alteração de ambiente ou reinício dos demais serviços.

Worker voltou a `running|healthy`, RestartCount 0. Consulta somente-leitura posterior mostrou avanço de derivados (40 concluídos, 1 processando e 15 em fila no snapshot durante exclusão pelo proprietário). Após o proprietário cancelar e excluir as fotos, a pasta ficou vazia, sem jobs restantes; fila geral de derivados mostrou 5746 completed e nenhum queued/processing/failed. Não atribuir a exclusão ao hotfix: foi ação expressamente comunicada pelo usuário. A validação integral depende de novo lote do usuário.

## Testes locais

- Antes do patch: 2 regressões falharam por lista ilimitada ainda visível; 2 testes passaram.
- Após o patch: 12 testes passaram em `credit-upload-status.test.tsx` e `upload-jpeg.test.ts` (o filtro adicional folder-upload-progress não encontrou arquivo de teste).
- ESLint dos dois arquivos alterados e `tsc --noEmit` passaram.
- OpenSpec strict e `git diff --check` passaram antes da publicação.
- Sem refatoração adicional: filtragem visual limitada ao status confirmado ilimitado; pendências, erros e operações finitas preservados.

## Build e publicação web

Build isolado sobre o próprio runtime anterior, sem atualização de Node/SO/dependências: Dockerfile dedicado e lockfile da revisão comprovada. O primeiro build falhou por NODE_ENV development herdado da instalação; corrigido somente o comando de build para NODE_ENV production, que concluiu compilação, TypeScript e 27 páginas. A primeira referência FROM por ID foi interpretada como repositório; resolvido com tag local conferida para a mesma imagem baseline, sem pull de versão nova.

Imagem publicada: `sha256:608eb2088cf68354abfa0fe0d59550bbaee0629d2a30c3fbdbfc0ec8b6b74e9a`, tag `markina-gallery-web:hotfix-upload-owner-20261130`. Fonte em `/home/ubuntu/pyp-hotfix-upload-owner-20261130` no servidor; Dockerfile final e fonte TSX preservados na branch exclusiva. Pacote de fonte original SHA-256 `8b8c95459a4ab737f513337ab1cb09d26f77f331cba80e880e9fca5f283f81e6`, com atualização posterior somente do Dockerfile documentada acima.

Smoke isolado em container efêmero sem rede, volumes ou dados de produção: `/api/health` e `/admin` retornaram 200. Publicação às 14:57 de 30/11/2026 somente da web, com `up -d --no-deps --no-build --pull never web`, usando cópia protegida da configuração efetiva e alterando somente a imagem. Contrato conferido por hash antes/depois: ambiente, comando, mounts, portas, healthcheck, política de reinício, segurança, limites e nomes das redes preservados. IDs de API, worker, banco, Redis, nginx, indexador e worker de ajuste preservados. Aviso Compose de container órfão da API é consequência do modelo de serviço único; não foi usado `--remove-orphans`.

Após publicação: `/api/health` e `/admin` públicos retornaram 200. Web, API, worker geral, indexador, ajuste, PostgreSQL e Redis saudáveis; worker geral com RestartCount 0 e nenhum traceback/deadlock/erro desde a recuperação no trecho consultado. Teste de integração local ampliado: **89 testes passaram em 4 arquivos**, incluindo editor da galeria e painel de processamento.

Navegador: aba original não permitiu retomar o debugger após inatividade. Uma aba nova no mesmo navegador conectado carregou a página autenticada, confirmou pasta vazia, zero disponíveis/preparando/falhas e botão Carregar fotos habilitado. Captura passiva de rede preparada nessa aba. A condição ilimitada durante um novo lote ainda precisa ser observada.

## Rollback

- Worker: restaurar política anterior com `docker update --restart=no markina-gallery-worker-1`. Parada do processo só se necessária, após avaliar jobs ativos; não descartar fila/fotos.
- Web: preservar imagem `sha256:d9dfa2dae3692688c93eebcb9daf9f988a48c9e4aa41ec391b276244ef88f7c6` e configuração efetiva anterior. Registrar receita exata de recuperação antes de publicar.
- Receita web: `sudo python3 /home/ubuntu/pyp-hotfix-upload-owner-20261130/hotfix_upload_owner_web.py rollback`. O script verifica lock, identidade, imagem, hash de configuração e modelo anterior antes de recriar somente web; healthcheck e preservação dos outros containers são conferidos. Recibo e modelo corrigido ficam em `/var/lib/markina-gallery/deploy-state/hotfix-upload-owner-20261130`, com diretório 0700/arquivos 0600, sem valores de ambiente neste relatório.
- A política aplicada por Docker update persiste no container existente. Recriação futura do worker precisa incorporar `docker/docker-compose.upload-hotfix.yml` sobre seu modelo efetivo ou preservar explicitamente `unless-stopped`. Não executar Compose genérico da branch de desenvolvimento.
- Próxima liberação deve reconciliar o recibo deste hotfix: os manifests históricos do bridge apontam para a web anterior e não foram reescritos para disfarçar a intervenção.

## Pendências

Acompanhar novo lote real até conclusão integral com contagem/hash/derivados, ausência de duplicatas e feedback único. Não declarar resolução integral somente por healthcheck ou fila vazia após exclusão. Deadlock transitório original não foi eliminado por alteração de algoritmo; o hotfix operacional remove a ausência de recuperação automática do consumidor. Nova ocorrência ou instabilidade requer investigação adicional delimitada, sem ampliar limites da fila como contorno.

## Segunda correção publicada
Em 30/11/2026 às 15:42–15:43, publicação autorizada novamente pelo proprietário. API a64bc9deda66acfcd6054c100508cfd6cbc2d52cd50394ec3e683cabc2669390; worker 99e386707350f68db09055537f1c24bfdb3ddd64dfda672798493f54c4510cc3. 9 testes PostgreSQL concorrentes, 11 contratos backend e 5 testes do operador passaram. Somente 3 módulos API e media.py worker alterados; dependências preservadas. Compose worker interrompeu recriação após criar candidato; retomado somente candidato, baseline parado preservado com nome markina-gallery-worker-pre-upload-lock-20261130 e candidato renomeado ao nome operacional. Sem dois consumidores ativos. Rollback via hotfix_upload_runtime.py rollback --service api --api-idle-confirmed ou --service worker, sob diretório remoto lock-fix. O proprietário dispensou acompanhamento do próximo lote; não declarar validação integral de upload novo. Tasks de aceite permanecem pendentes até resultado humano.

## Terceira investigação e publicação — 30/11, 18:39–18:41 Brasília

O teste do proprietário após a segunda publicação falhou: 240 registros, 238 análises ready e 2 receiving; 238 jobs convencionais concluídos (233 em uma tentativa, 5 em duas). Ajuste opcional tinha 212 ready, 3 failed e 23 fotos sem linha de ajuste. Não eram apenas prévias em espera: logs continham preview_adjustment.enqueue_failed e novos deadlocks. O proprietário excluiu a pasta. Não houve operação nossa de exclusão ou reenvio.

Dois ciclos foram comprovados nos logs PostgreSQL e reproduzidos localmente: pasta bloqueada pelo cadastro contra galeria bloqueada pelo processamento e FK do INSERT; conta bloqueada pelo gerador contra galeria bloqueada pelo indexador e FK do embedding. A correção anterior não cobria esses ciclos. Os testes ampliados chegaram a **14 casos PostgreSQL reais passando**, incluindo contraprovas que continuam reproduzindo a falha original e o cadastro galeria→pasta corrigido. Dois testes de transação/conta suspensa passaram; Ruff e OpenSpec strict passaram. A execução ampla em SQLite memória teve 54 passados e 2 falhas por ausência de tabela em conexão de thread do HTTP; repetição com SQLite em arquivo externo iniciou sem essas falhas, mas seu resultado final ainda estava pendente ao registrar este checkpoint. Não declarar a suíte ampla inteiramente aprovada antes de coletar o resultado.

Patch API: somente main.py, na função register_folder_photo_asset, consulta parent_id sem lock, bloqueia a galeria antes da pasta e revalida a relação ao bloquear a pasta. Patch worker: somente media.py e payment_availability.py; opt-in NO KEY UPDATE na serialização da conta do gerador, mantendo modo antigo para outros consumidores. Suspensão/encerramento permanecem incompatíveis com o lock. Comparação das imagens comprovou preservação de todos os outros módulos Python e das versões de dependências. Sem alteração de schema, modelos, parâmetros de capacidade ou carteira.

API publicada: `sha256:995d56b3f8226fedbc92a94af2eb081d5b9347f2ffe4e38e0ea1b98225a47082`.
Worker publicado: `sha256:e2942aa80996d13b718892d951a14af9407b3c1c3ae41fd0277b07adfe9d6875`.
Baselines de rollback: API `a64bc9de...`, worker `99e38670...`, preservados. Recibo exclusivo `/var/lib/markina-gallery/deploy-state/hotfix-upload-parent-20261130`. Fontes operacionais em `/home/ubuntu/pyp-hotfix-upload-owner-20261130/parent-fix/`. Rollback: `sudo python3 -B /home/ubuntu/pyp-hotfix-upload-owner-20261130/parent-fix/scripts/hotfix_upload_parent_runtime.py rollback --service worker` e equivalente `--service api --api-idle-confirmed`, com requisições drenadas.

Trocas individuais sob lock de release, sem migration e sem alterar web, indexador ou ajuste. Worker passou prova estrita e semântica; API ficou healthy mas o hash bruto de inspect divergiu após recriação. O modelo efetivo completo salvo passou em prove_service_model antes de aceitar a publicação. Operador agora comprova o modelo salvo se houver diferença de representação de binds, sem aceitar valores de ambiente, mounts, portas ou segurança por inferência. Cinco testes do operador passaram novamente. As duas aplicações estavam healthy com RestartCount 0 às 18:41:28; health público e /admin retornaram 200. Isso comprova publicação/saúde, não conclusão de um novo lote. Navegador estava indisponível para este chat na terceira investigação; diagnóstico foi feito por SSH somente-leitura e contagens reais.

Aceite integral continua pendente: novo lote deve concluir recebimento de todas as fotos, processamento convencional, ajuste opcional e contagens sem duplicações. Não tratar ausência de novos deadlocks sem carga como comprovação suficiente.

### Conclusão da fase de escrita da terceira correção

A revisão antes de liberar novo teste identificou que import_photo_source volta a bloquear PhotoFolder após o commit de receiving e antes de finalize_source. Esse caminho também foi corrigido para readquirir a galeria antes da pasta, revalidando elegibilidade. As três falhas de ajuste do lote anterior coincidem com deadlocks nos logs PostgreSQL nos mesmos segundos; não são apenas falhas de motor inferidas pelo texto genérico.

API final publicada: `sha256:daf398d352b26c299c4f5c077a338e90bb230a2620e4f0d57d0581e64a04a890`, tag `markina-gallery-api:hotfix-upload-parent-source-20261130`. Worker permanece `e2942aa80996...`. O AST da API final comparado à segunda publicação confirmou diferenças somente em `register_folder_photo_asset` e `import_photo_source`, além dos gates já publicados anteriormente. O patch exige o hash exato do módulo de origem e compila o resultado antes da escrita; imagens são derivadas das próprias baselines, sem dependências novas.

Validação coletada: **56 testes locais de mídia/transação passaram** com SQLite memória compartilhada entre threads; a tentativa SQLite em arquivo foi encerrada após ficar muito mais lenta e substituída pelo mesmo banco sintético compartilhado. **14 testes PostgreSQL reais passaram**, preservando contraprovas dos ciclos antigos e comprovação de serialização de encerramento. **5 testes do operador passaram**, Ruff e OpenSpec strict passaram.

Um teste de importação executado dentro da imagem candidata, em container efêmero sem rede, passou usando somente as fixtures locais montadas read-only. A suíte completa nessa imagem teve 43 passados e 11 falhas de FK nas fixtures anteriores à chamada do fluxo; três casos representativos foram repetidos na baseline a64bc9de e na candidata, com as mesmas três falhas de FK em ambas. Não declarar essa suíte dentro da imagem inteiramente verde. As tentativas iniciais sem fixtures sintéticas adequadas falharam por chave TOTP de teste ausente e FK de tenant; não foram falhas de produção nem usaram segredos reais.

Publicação final somente API, sob lock e após confirmar zero requisições de novo upload nos dois minutos anteriores. Configuração efetiva e hash bruto preservados; IDs dos outros containers preservados. API e worker healthy, RestartCount 0, sem traceback/deadlock/HTTP500 nos logs desde seus respectivos inícios no snapshot posterior. Web, ajuste e indexador continuam nas mesmas imagens. Health e /admin públicos retornaram 200. O RestartCount 14 do indexador é anterior a esta publicação e não foi zerado nem tratado como prova de estabilidade sob carga.

Recibo complementar: `/var/lib/markina-gallery/deploy-state/hotfix-upload-source-20261130`. Rollback da última troca: `sudo python3 -B /home/ubuntu/pyp-hotfix-upload-owner-20261130/parent-fix/scripts/hotfix_upload_source_runtime.py rollback --service api --api-idle-confirmed` retorna à imagem intermediária 995d56b3. Para regressar à segunda publicação a64bc9de, executar depois o rollback API do operador parent; worker tem rollback independente pelo operador parent para 99e38670. Usar somente com requisições drenadas; nenhuma receita remove fotos, filas ou schema.

O próximo passo depende do lote escolhido pelo proprietário. Não iniciar upload, excluir pasta nem declarar o aceite integral automaticamente. O hotfix permaneceu na mesma branch/worktree dedicada, sem alteração das bases de integração, PRs 441/443, redesign ou desenvolvimento SaaS.

## Primeiro lote concluído após terceira correção — verificação às 19:15 Brasília

O proprietário pediu verificar somente o primeiro lote e informou que iniciaria outro maior na mesma pasta, dispensando acompanhamento até novo pedido. Esta verificação foi somente-leitura e limitou os agregados e arquivos aos registros criados entre 18:53:02.718160 e 19:08:31.038546 de 30/11/2026 (UTC 21:53:02.718160 a 22:08:31.038546), evitando incluir o segundo lote.

Resultado: **241 fotos registradas e disponíveis**, 241 análises ready, 241 jobs convencionais completed (239 em uma tentativa e 2 em duas), 241 ajustes ready sem erro, 241 jobs faciais completed sem erro. Derivados ready: 241 admin_preview, 241 client_preview e 241 thumbnail. Zero chaves de armazenamento duplicadas e zero fingerprints de conteúdo repetidos dentro do lote.

Integridade somente-leitura: **723 derivados convencionais e 241 ajustados verificados com PIL.verify**, zero ausentes, inválidos, caminhos fora da raiz ou dimensões convencionais divergentes do banco. As 241 fontes temporárias já tinham deleted_at após lifecycle de processamento concluído; não tratar descarte previsto como perda. A verificação não leu nem expôs pixels, nomes individuais, hashes individuais ou dados pessoais no relatório; nenhuma foto foi copiada para fora da infraestrutura.

Ressalva operacional: a janela do lote registrou 31 respostas HTTP503 da API, zero HTTP500 e zero deadlocks na API. O worker geral sofreu **dois eventos de deadlock**, às 18:59:34 e 19:01:26, ao bloquear parent_gallery; recuperou automaticamente. Snapshot: API healthy RestartCount0; worker geral healthy RestartCount2; ajuste healthy RestartCount0; indexador healthy RestartCount16 (14 no checkpoint anterior). Não foi estabelecida nesta verificação a causa dos dois incrementos do indexador. O lote está concluído, mas não declarar erradicada a concorrência residual nem fechar 1.4/3.2. Não houve alteração operacional nem acompanhamento do segundo lote.

## Segundo lote — conferência solicitada e interrompida antes de novos lotes

O proprietário informou seleção de 300 arquivos e queda de energia, com retorno do upload após restabelecer a conexão. Registros novos na mesma pasta: **291**, criados entre 30/11/2026 19:26:13 e 22:24:36 Brasília (UTC 22:26:13 a 01:24:36 do dia seguinte). API e nginx concordam em 291 POST metadata201 e 291 PUT source202, com 24 PUT503 e sem HTTP500 nesse fluxo. Os nove arquivos de diferença para os 300 informados **não estão esclarecidos**; usuário não lembra de aviso de repetidas. Não afirmar que foram pulados por duplicação nem recebidos pelo servidor. Zero chaves e zero fingerprints duplicados na pasta na consulta.

Último snapshot antes de parar acompanhamento (30/11 às 22:31:23 Brasília): 291 análises ready e 291 jobs faciais completed; 288 fotos disponíveis, 288 jobs convencionais completed e 288 ajustes ready; três jobs convencionais processing aguardando recuperação por lease de dez minutos, atualizados às 22:22:02, 22:22:34 e 22:24:11. Não declarar esses três concluídos. Integridade parcial anterior: 864 derivados convencionais e 282 ajustes verificados com PIL.verify, zero missing/invalid/caminhos indevidos. Os ajustes adicionais até 288 não foram verificados fisicamente neste checkpoint.

Na janela do segundo lote, nove novos eventos de deadlock no worker geral; no snapshot worker healthy RestartCount11, indexador healthy RestartCount19, API healthy RestartCount0 e ajuste healthy RestartCount0. Reinícios não equivalem a processamento completo. As respostas403 observadas eram exclusivamente de webhook WhatsApp, sem registro de recusa403 nas rotas de upload deste lote; não ampliar investigação para essa integração.

O proprietário decidiu enviar mais lotes na mesma pasta e pediu expressamente **não acompanhar**, informando que trará as quantidades depois. A leitura periódica somente-leitura foi interrompida; nenhuma configuração, job, foto ou serviço foi alterado. Não misturar novos registros aos 291 deste segundo lote; usar o limite superior de created_at `2026-12-01T01:24:36.165609Z` em futura reconciliação. Continuar somente quando solicitado. A validação integral do segundo lote e da diferença de nove arquivos permanece pendente.

## Terceiro lote de 177 — snapshot solicitado às 22:45–22:46 Brasília

Após pedido explícito de verificação, consulta somente-leitura separou o terceiro lote por created_at maior que `2026-12-01T01:24:36.165609Z` e até `2026-12-01T01:43:26.341447Z`. Foram confirmadas **177 fotos registradas e análises ready, 177 jobs faciais completed**; 174 fotos disponíveis/jobs convencionais completed e três processing. Ajustes passaram de 146 para 152 ready durante a conferência, restando 1 processing/21 queued além das três fotos sem prévia convencional concluída. Zero fingerprints de conteúdo duplicados na pasta.

Integridade parcial do terceiro lote: 522 derivados convencionais e 152 ajustes verificados com PIL.verify, zero ausentes/inválidos. Os três jobs convencionais pendentes tinham updated_at UTC 01:36:15, 01:38:39 e 01:38:53, uma tentativa cada; ainda aguardavam a recuperação de lease. Não declarar terceiro lote completamente processado neste snapshot.

Atualização independente do segundo lote, limitado ao seu intervalo anterior: **291 disponíveis, análises ready, jobs convencionais completed, ajustes ready e jobs faciais completed**; as três pendências anteriores foram recuperadas. Isso não esclarece os nove arquivos de diferença para a seleção informada de 300.

Ressalva do terceiro lote: logs da janela UTC 01:33:00–01:45:35 mostram quatro novos deadlocks no worker geral, zero HTTP500 na API e 16 HTTP503 com retries. Serviços healthy, mas worker geral RestartCount15 e indexador21. Portanto a concorrência residual continua aberta, mesmo com recebimento das 177 fotos completo. Nenhum serviço, código, job ou dado foi alterado nesta verificação.

## Lote posterior de 1910 — conferência solicitada em 01/12
Servidor: 1910 registros novos após UTC2026-12-01T01:43:26.341447Z; 1909 disponíveis, análises ready, jobs convencionais completed, ajustes ready e jobs faciais completed. Uma análise receiving, correspondente ao ordinal55 por created_at, sem job convencional concluído. Zero fingerprints repetidos dentro do lote. Total da pasta2619 registros/2618disponíveis.
A mensagem relatada Upload interrompido54de1910 é calculada incorretamente: o laço continua após erro, guarda firstFailure e ao final usa firstFailure.index como current. O valor54 corresponde ao índice zero-based do primeiro erro (55ºarquivo), não ao total de arquivos aceitos. Há portanto erro de contagem visual e uma pendência real, não sucesso integral. Esta conferência não alterou dados nem reenviou arquivos; correção visual/recuperação da pendência não foram executadas neste checkpoint.

## Correção do resumo visual — 01/12/2026

Pedido do proprietário: corrigir o resumo do upload preservando a operação de lotes grandes. Alteração exclusivamente web: contador confirmado incrementa após uploadJpeg resolver; primeira falha continua guardando mensagem/arquivo, mas sua posição não calcula o total. Erros finais exibem envios confirmados e arquivos sem confirmação; se todos enviados mas fechamento falhar, indica fechamento pendente. Não alterou bytes/retries, créditos, APIs, workers, schema ou foto receiving do lote anterior. Não há reenvio automático.

Três regressões do editor falharam antes do patch e passaram depois: erro de envio seguido de sucesso, erro de cadastro seguido de sucesso, todos enviados com fechamento pendente. O teste confirma também o envio do arquivo posterior ao erro e o fechamento durável. Suíte focada ampliada: **91 testes passaram em 4 arquivos**. ESLint dos três arquivos alterados: zero erros e 11 warnings preexistentes fora dos trechos modificados; TypeScript noEmit passou. Cinco testes do operador passaram. OpenSpec strict e diff-check passaram. Sem refatoração adicional elegível: contador e resumo têm responsabilidade local e não justificam mudar pipeline.

Build ARM64 de produção passou compilação, TypeScript e 27 páginas, preservando runtime Node/Next/React e lockfile da web atual. Imagem anterior `sha256:608eb2088cf68354abfa0fe0d59550bbaee0629d2a30c3fbdbfc0ec8b6b74e9a`; nova imagem `sha256:580817c2e2e5915d1618da20bb10b484f8fddd7a0adffad43c34e737c45ee46d`, tag `markina-gallery-web:hotfix-upload-summary-20261201`. Pacote frontend/operador SHA256 `db62e5641373ec657cf6ad67298f0532b931b5b3d330eaf71cffbd819f09578b` conferido no servidor; somente frontend entrou no build, sem código backend desta branch.

Smoke isolado sem rede/volumes/dados reais: health e admin200. Publicação somente web sob lock global, preservando contrato bruto/semântico, ambiente, mounts, portas e IDs de todos os outros containers. Web healthy, sem reinícios; health e /admin públicos200 após troca. Domínio/porta interna permanecem markina.pickyourpic.com.br/3000, nginx existente preservado. Não declarar nova validação de upload real apenas com esse smoke: regressões funcionais foram verificadas pelos testes locais; nenhum lote foi iniciado pelo executor para provar a nova mensagem.

Recibo protegido: `/var/lib/markina-gallery/deploy-state/hotfix-upload-summary-20261201`. Fontes operacionais: `/home/ubuntu/pyp-hotfix-upload-owner-20261130/upload-summary/`. Rollback: `sudo python3 -B /home/ubuntu/pyp-hotfix-upload-owner-20261130/upload-summary/scripts/hotfix_upload_summary_runtime.py rollback --service web`, retornando à imagem608eb208 preservada sem tocar outros serviços. A mensagem já retida no estado de uma aba antiga não é recalculada retroativamente; carregar nova página após concluir envios para usar o patch nos próximos lotes. Uma foto incompleta do lote1910 continua uma pendência independente; o resumo não deve escondê-la.
