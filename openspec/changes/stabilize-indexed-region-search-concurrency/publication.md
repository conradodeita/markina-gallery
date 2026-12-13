# Preparação de publicação facial no schema 0135

## Publicação verificada em 09/12/2026

A [CI da main](https://github.com/conradodeita/markina-gallery/actions/runs/48319260094) aprovou a revisão de suporte `394828f75cbb5a0e1a627ea58072a204546ee3d8`. O [inventário da restauração](https://github.com/conradodeita/markina-gallery/actions/runs/48327341421) comprovou que os originais já estavam saudáveis. A [confirmação protegida](https://github.com/conradodeita/markina-gallery/actions/runs/48329709959) registrou `restoration_verified` para a tentativa anterior, sem repetir a restauração.

O proprietário aprovou o [inventário de publicação](https://github.com/conradodeita/markina-gallery/actions/runs/48330245259) e a execução no ambiente `production`. A [publicação protegida](https://github.com/conradodeita/markina-gallery/actions/runs/48330555199) terminou às 12h03 BRT com `published_verified`, produto `6c38d9180dd61b6252b735d2108eabac1f75132c`, schema `20261207_0135` e fingerprint `02ebd600fc83761d6596f145a523eeb8bc122afa48106cbfedad332d46dc98c9`. O recibo comprovou a preservação de 85 contêineres fora da troca, incluindo o candidato abandonado da primeira tentativa. Os quatro originais permanecem retidos e parados.

| Serviço | Candidato confirmado | Imagem preparada confirmada |
| --- | --- | --- |
| API | `a032fdc1b503` | `c09054ad7618` |
| face-search-worker | `736664a518ce` | `75c7fb1fc098` |
| face-maintenance-worker | `88493681996e` | `f9e4370a3e2e` |
| face-index-worker | `dcaf8538e66d` | `601775631297` |

A conferência somente leitura confirmou os quatro candidatos saudáveis, com zero reinícios e limites originais. O worker de ajuste manteve contêiner `9a2bcc92e6f5`, imagem `0d32ad3b30ea`, zero reinícios, 0,5 CPU e 768 MiB. A ajuda do binário confirmou RawTherapee 5.13. A web permaneceu no contêiner `97c3377098a6`. A página inicial, `/api/health` e `/api/branding/login-photo` retornaram HTTP 200. A foto de login manteve SHA-256 `35557fb830997f3ea49c758646ca32f030991755ea45a1cc6ae5e1889a892307` e cache `private, no-store`. O banco confirmou schema `20261207_0135` e a consulta agregada não encontrou buscas faciais criadas nos 15 minutos anteriores à conferência. Essa verificação operacional cobriu o runtime publicado.

## Aceite funcional em produção

Em 09/12/2026, após a publicação, o proprietário testou a busca facial em produção e confirmou que o recurso estava saudável. O aceite cobre o funcionamento observado no teste manual relatado pelo proprietário. O relato não incluiu medições de latência, taxa de conclusão ou concorrência, nem detalhes sobre a origem da busca testada.

## Incidente da publicação 48308619265 e recuperação

**Atualização: recuperação direta autorizada pelo proprietário e concluída em 09/12/2026 às 10:11:29 BRT (13:11:29 UTC).** O plano foi novamente validado antes de executar. Candidato search permaneceu parado e foi renomeado como abandoned; os três consumidores originais foram iniciados, seguidos da API, todos saudáveis. Nginx existente passou nginx -t e recebeu reload. Conferência posterior: mesmos IDs/imagens originais; HTTP 200 em /, /api/health e /api/branding/login-photo; schema 20261207_0135. RawTherapee manteve ID 9a2bcc92e6f5, imagem 0d32ad3b30ea, saudável, restart 0, 0,5 CPU/768 MiB. Nenhum dado, fila ou configuração foi alterado pela recuperação. O journal protegido da publicação falha permanece preservado; não simular conclusão do recuperador protegido, que não foi executado. A correção facial segue não publicada e exige correção/validação do publicador antes de nova tentativa. Os parágrafos seguintes preservam a sequência do diagnóstico anterior à recuperação.

Inventário 48307686702 aprovado, fingerprint `1deea9042cb5dfc93d264e2718bde800f3035ae01fbdc115a91b5141144ad25f`. Publish encerrou com candidate_configuration_changed após parar API/três consumidores, reter o search original e criar candidato search sem iniciá-lo. Comparação somente leitura identificou exatamente HostConfig.OomKillDisable: null no original, false no candidato. As demais Config/HostConfig/mounts coincidem. Os originais estão preservados e parados; RawTherapee continua saudável e intacto. Não declarar publicação concluída.

Na revisão que falhou, o inventário de recuperação também exigia igualdade estrita e recusaria o candidato. O plano de restauração foi validado em dry-run contra o journal antes da autorização e execução registradas acima.

O publicador corrigido cria e confere os quatro candidatos antes de interromper a API. Revalida o inventário e a drenagem após a criação. Compara `null` e `false` como representações do padrão apenas em `HostConfig.OomKillDisable`. Um ensaio no Docker local confirmou criação com original em execução, validação de configuração, troca de nome e início na mesma rede com o alias preservado usando contêineres sintéticos. Testes também conferem rejeição de divergência real, nova busca durante preparo, perda da resposta de criação, recuperação após falha HTTP e reconhecimento do journal anterior com nenhuma alteração nos contêineres já restaurados.

Após integração e CI da main, a próxima operação é `recovery-inventory` para o fingerprint de 48308619265. Se o inventário comprovar a restauração anterior, a operação protegida `recover` confirma o HTTP e o schema e registra `restoration_verified`. A operação de confirmação não repete a restauração. Uma nova publicação usa a partir daí um inventário atual e aprovação específica de produção. As imagens provadas em 48305770913 continuam elegíveis enquanto os IDs, a base e o manifesto coincidirem.

## Correção do preparo após integração

PR #536 integrado na main `6ae09629`, CI `48230219145` aprovada. Prepare `48287679240` foi aprovado pelo proprietário, mas falhou antes de produzir candidatos/manifest. Nenhum serviço foi substituído. Probe isolado da API e aplicação git apply --check sobre fontes efetivos passaram no servidor. Reprodução local do FROM sha256:image-id falhou: BuildKit tratou a referência como docker.io/library/sha256. A correção usa tag local própria derivada do ID, recusa tag ocupada por outra imagem e confere o ID após marcar; build fixa linux/arm64. O ensaio local passou com pull=false/network=none, preservando Config e camadas da base ARM64 (Docker Desktop exige inspect --platform ao resolver um índice multiarch). Testes: 13 unittest, 11 executados e dois POSIX já existentes reservados ao Linux; Ruff e OpenSpec strict passaram. Nova CI/revisão e novo prepare protegido continuam necessários; não reutilizar a execução falha.

## Autorização e escopo

Em 09/12/2026, após recomendação de integração/publicação controlada da correção local, o proprietário solicitou aproveitar o momento sem uso de reconhecimento facial para implementá-la. Preparar a integração e o caminho protegido de publicação, respeitando os gates humanos existentes. Não autoriza mudança de capacidade, modelos, pesos, thresholds, retenção, schema ou credenciais. Preservar RawTherapee e a exceção pendente do lote anterior.

## Main e inventário somente leitura

Remoto main `c72f40ec6be08e1281d349defc08edcaff35a07c`; worktree/branch dedicadas continuam baseadas nessa revisão. API/web em produto `b24e76e0`, schema `20261207_0135`. Host `clearbudget-vnic`, aplicação `https://markina.pickyourpic.com.br`, proxy atual `127.0.0.1:8080`; serviços observados saudáveis e disco com 107 GiB disponíveis.

Em 09/12 às 00:51 BRT aproximadamente, a consulta READ ONLY encontrou uma busca por upload ainda searching/processing, e oito cleanups queued com available_at futuro. O pedido de janela sem uso não substitui essa verificação: não interromper a busca ativa; a publicação precisa revalidar a drenagem sob lock antes da troca.

| Serviço | Contêiner atual (prefixo) | Imagem atual (prefixo) | Limites atuais |
| --- | --- | --- | --- |
| API | 9211a23d3369 | 427745816ee8 | Sem teto específico observado |
| web | 97c3377098a6 | eb2dd415e427 | Sem teto específico observado |
| face-search-worker | bda8017ec6d2 | f81cf4a7606d | 0,75 CPU / 512 MiB |
| face-maintenance-worker | b04c57313a63 | ed8e1b063411 | 0,25 CPU / 256 MiB |
| face-index-worker | b2451302c598 | fdb6e5830f9e | 1 CPU / 768 MiB |
| preview-adjustment-worker | 9a2bcc92e6f5 | 0d32ad3b30ea | 0,5 CPU / 768 MiB |

O worker de prévias permanece fora do escopo da troca e conserva a imagem dedicada com RawTherapee 5.13. Busca e manutenção faciais usam imagem-base de revisão `09d5dfd4`; indexador usa `3e80c336`. Esses runtimes precisam receber os módulos afetados de forma compatível, sem substituir suas dependências/modelos por um build novo não comparado.

## Caminho de publicação

O publicador `login-photo-0135-publication.yml` cobre apenas API/web e não resolve os workers faciais. O publicador de upload fixa o indexador histórico e um baseline anterior de API/web; o operador histórico de restauração facial fixa schema 0090. Não executá-los diretamente para esta correção nem retirar seus checks para forçar compatibilidade. Preparar uma operação específica ao inventário atual, reutilizando as provas/journal/bloqueios e gates aplicáveis, com testes sintéticos antes da execução.

Plano: obter CI da correção integrada, preparar candidatos a partir das imagens exatas inventariadas com somente os módulos revisados, provar preservação de dependências/modelos/configuração, inventariar os serviços fora da troca, aguardar jobs ativos terminarem, substituir somente os serviços afetados retendo originais para recuperação e validar saúde/schema/HTTPS. Manutenção/consumidores devem ser coordenados para não disputar tarefas durante a troca; nenhuma exclusão de fila ou referência é permitida. O plano final e seu inventário serão apresentados antes de executar a publicação. Publicação ainda não realizada.

## Canal implementado e validação local

Workflow específico `facial-concurrency-0135-publication.yml`, com operações separadas prepare, inventory, publish, recovery-inventory e recover. Todas passam pelo environment production e sua revisão humana existente; SHA exato da main com CI push aprovada e fingerprint são revalidados no host, sob o lock global de publicação. Não aprovar o próprio deployment nem reutilizar workflows históricos incompatíveis. A integração deve preservar o commit de produto como ancestral (merge commit), pois o canal confere a ascendência e ausência de mudanças posteriores em backend/frontend/docker.

Os candidatos são overlays nativos das quatro imagens exatas. O patch `c72f40ec..6c38d918`, limitado a cinco módulos, foi aplicado localmente sobre fontes efetivamente lidos da API e do worker facial, após conferência dos hashes originais. Os fontes efetivos dos três workers eram iguais nesses módulos, embora suas labels históricas sejam distintas. Não adicionar esses snapshots temporários ao Git. A preparação protegida ainda precisa comprovar imagens, assets, metadados e imports no ARM do servidor antes de qualquer troca.

Contratos locais: 12 testes unittest, dez executados no Windows e dois POSIX reservados ao Linux. Sete testes de aprovação/cutover/recuperação passaram em Docker Linux; prova adicional com Docker Engine local confirmou clonagem com Config/HostConfig/mounts preservados, sem iniciar serviços ou publicar portas. Casos cobrem SHA/main/CI e revisão humana, fingerprints incorretos, drift antes de efeitos, timeout sem SIGKILL, preservação dos originais, falha HTTP após troca e descoberta do candidato após perda da resposta de criação. Rehearsal completo no contêiner de validação encontrou ausência do executável git nesse ambiente; o teste de patch passou no Windows e será executado no runner CI com git instalado. Nenhuma alteração de produto foi necessária por essa limitação da imagem local.

Ruff direcionado para Python 3.10, compilação, 27 testes da política/classificação de CI, OpenSpec strict e diff check passaram. O novo conjunto de publicação está vinculado ao job backend-quality. A CI inicial do produto `48224185503` ainda tinha dois shards em execução, sem falhas observadas no último check; o suporte de publicação precisa de nova CI na revisão enviada. Não declarar estes checks como publicação ou aceitação em produção.

Na troca haverá pausa temporária da API; web, Nginx, banco, filas, workers gerais e RawTherapee são preservados. API retorna por último, após os três consumidores saudáveis, seguida de reload do proxy existente para renovar DNS. Nenhuma nova porta/subdomínio, migration, instalação de dependências, descarga de modelos ou mudança de limite operacional. O inventário READ ONLY de 09/12 às 00:53:27 BRT já não encontrou buscas pendentes; a drenagem continua obrigatória no instante da publicação.
