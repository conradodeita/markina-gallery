# Plano da manutenção B1 — preparação, sem operação autorizada

## Estado comprovado em 02/12/2026

A preparação em memória não instalou arquivos nem alterou serviços. O Nginx Markina tem três binds somente leitura, e a configuração histórica não pode ser sobrescrita. O par proposto preserva o documento original e muda exclusivamente a origem de `/etc/nginx/nginx.conf`.

- Container: `6056df0d352f848b194d717d64be98263173d56973503198da47115267190170`.
- Imagem: `sha256:96868d9fa38f469a86d2f25787e43ee9ad330339d30be260aa9f5a338bb03751`.
- Binding integral: `67964eeb53de581c1e6bd0e03aea6bafefd48a6f5b95830f4a8d45549245e05c`.
- Modelo original privado: `/var/lib/markina-gallery/deploy-state/nginx-provenance/c0ce1e618fc50e074743f7c628d5e9688def3616727523e482d40e4156e9e777/candidate.compose.json`.
- SHA256 dos bytes desse modelo: `da1f66c44dbdfc3b5ab66ec52674a1afa01f96f35cae4f18228fee7a6d781dbd`.
- Modelo original resolvido: `11db942f03a8a15ebf00c1ac221a5b7df4b2bad692041cc670a33ce5950a93c0`.
- Configuração candidata: `da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992`, 3244 bytes.
- Modelo candidato privado, digest canônico: `cf640c21e7f65779d52310641e11b30d3402744ac58a4593d254507ae092a605`.
- Modelo candidato resolvido: `6cd2d304bdce6846f7d3f970b4bc10f47c6a2c8b6247d794a6c9e18174216154`.

Os hashes de modelos canônicos usam `bridge.digest`; o hash do arquivo original usa os bytes efetivos. Não confundir as duas representações. A assinatura HMAC/manifesto de provenance existente foi conferida somente em memória; chave e configuração não foram emitidas. Todas as identidades/configurações dos containers permaneceram iguais antes/depois da preparação.

## Escopo proposto e impacto

Somente o container Nginx do projeto `markina-gallery`. Preservar imagem, nome, ambiente, políticas, redes externas já existentes, porta `127.0.0.1:8080 -> 80/tcp`, `mime.types`, `default.conf` e suas origens. O hostname público permanece `markina.pickyourpic.com.br`. Nenhuma alteração de DNS, TLS, Nginx Proxy Manager, rede, porta ou recurso de outro projeto.

A troca e a reversão exigem recriar o Nginx Markina; haverá breve indisponibilidade HTTP durante cada recriação. Após a troca, as rotas de aplicação retornam503 enquanto a manutenção estiver ativa. Não prometer tempo zero de indisponibilidade ou duração garantida sem ensaio. Esta janela de proxy não autoriza parar writers, executar migration, converter carteira, publicar aplicação ou ativar scheduler.

## Gates antes de qualquer aplicação

1. Implementação operacional e regressões proporcionais concluídas; CI verde no SHA exato integrado e bundle/paths B1 reconciliados. O preparador puro atual não é executor de manutenção.
2. Inventário imediatamente atualizado, proxy/modelo/arquivos/redes e versão Compose iguais ao plano aprovado, sem writer/cliente desconhecido. Drift invalida o plano.
3. Plano de janela e impacto aceito pelo proprietário, com autorização operacional explícita para o SHA/fingerprint. A autorização de código/CI não cobre recriação remota.
4. Sob lock comum do release, instalar arquivos privados imutáveis em raiz própria `/var/lib/markina-gallery/b1-maintenance` com ancestrais root e sem alterar `deploy-state` ou suas permissões. Preservar par original/candidato e recibo; conferir ownership, ausência de links, hashes e configuração real montada.
5. Provar sintaxe da candidata em ambiente isolado compatível antes da troca. Não reutilizar o operador0090, Compose genérico nem o comando API/web de reload como instalador de manutenção.

## Aplicação implementada localmente — ainda não executada no servidor

- Revalidar o proxy e todos os peers, mantendo o lock comum e registrando estado anterior.
- Parar somente o Nginx comprovado de forma graciosa com SIGQUIT e sem fallback SIGKILL. O mecanismo histórico `docker stop --timeout -1` é candidato de reutilização; timeout/retorno incerto interrompe o fluxo, sem repetir nem remover container em execução.
- Somente após provar saída normal, sem OOM/restart, recriar exclusivamente `nginx` com o modelo privado candidato, sem dependências, pull ou build. Não usar `compose down` nem remover volumes/redes/imagens.
- Provar imagem/configuração/binds/redes/porta e hashes, sintaxe, saúde `/healthz` e503 nas rotas de aplicação via HTTPS público e acesso local aprovado. Conferir `/api/health` enquanto a API ainda estiver ativa; ela pode ficar indisponível durante a drenagem posterior e não é evidência isolada de manutenção.
- Registrar novos IDs/fingerprint em recibo próprio B1, sem reescrever os manifests de provenance/bridge históricos. A prova de manutenção não autoriza migration por si só.

## Reversão proposta

Usar o modelo original privado comprovado, com os arquivos originais intactos. Revalidar a identidade da candidata instalada antes de pará-la; nunca selecionar container só pelo nome. Aplicar a mesma parada graciosa e recriação restrita, conferir bytes/binds/imagem/configuração e respostas200 esperadas. Em caso de falha ou estado incerto, preservar evidências e manter o tráfego bloqueado quando possível; não repetir comandos cegamente nem reiniciar writers para contornar o gate. Depois de migrations, eventual liberação de tráfego depende da compatibilidade e recuperação do B1 completo, não apenas do proxy.

## Limites atuais

Biblioteca `global_postgresql_maintenance_executor.py` implementa instalação privada, journal, lock comum efetivamente adquirido, teste de sintaxe isolado e aplicação/reversão por comandos restritos. Testes POSIX reais para arquivos/lock; roundtrip com Docker/HTTP sintéticos; teste de sintaxe Nginx real local com fontes sintéticas, network none/rootfs RO e somente capability CHOWN para validar os diretórios de cache, sem portas e sem pull. O container de teste encerrado é removido por ID/label comprovados e sua ausência conferida; timeout não autoriza matar o teste.

Nenhuma instalação de manutenção, parada, recriação, reload, HTTP503 ativo, migration ou publicação B1 foi realizada no servidor. Atualização03/12: caller e workflows protegidos de compatibilidade/publicação já estão implementados na main3e42ae58 (PR490), incluindo autenticação real de CI/main/environment/reviewer e ligação com drenagem/publicação. A reabertura dedicada comprova inventário derivado do programa aprovado; a reversão comum continua recusando peers divergentes. Portanto não reimplementar wrapper, loader, journal ou ligação já existentes. Faltam provisão/revisão operacional e execução real, não essas bibliotecas. Tasks16.4/17.3/6.4 continuam abertas pelo gate operacional. A correção LANG/pins da PR491 já foi integrada em98319d94; CI main47109141576 success, com verificação estrita dos14jobs obrigatórios. Pacote final47113186412 construído/validado, revisão do ambiente global-backup-release pendente; bundleSHAc8514c1b07b19dad97e1534a24c2aa5f606f6402957986f772236bce3bd8289b, manifestoSHA7e6229690afb2f68061a4c5041bb017bacf603c9610e1a30c7e8a79a5f71a78f. Todos os quatro modelos passaram na resolução/prova real somente leitura, sem importação/escrita/alteração de serviços.

## Sequência operacional restante — sem autorização implícita

1. Com integração491/CI main verde comprovados, produzir bundle do SHA98319d94; conservar pacote3e42 como histórico. Verificar quatro configs ARM64, manifesto dos250paths e hash do bundle. Preparar inventário/capacidade/modelos em memória. Apresentar SHA, digests, diretórios e impacto antes de provisionar raiz privada b1-maintenance, cache do bundle e contextos. Arquivos0700/0600, imutáveis e sem sobrescrever históricos; carregar somente imagens verificadas após autorização específica. Essa preparação não ativa manutenção nem para serviços.
2. Com revisão própria do ambiente global-backup-release, executar workflow de compatibilidade: PG temporário e probes nas três imagens faciais originais, sem DB ativo, Redis, fotos ou entrypoints de worker. Limites512MiB/0,5CPU por container, somente DB e um probe simultâneos (até1GiB/1CPU), networknone/sem portas, recursos próprios identificados e cleanup comprovado. Nenhum resultado sintético local substitui esse recibo dedicado.
3. Com contexto/programa exatos, apresentar janela e impacto e obter aprovação operacional própria: manutenção503, drenagem comprovada, backup novo antes da migration0126→0133, troca somente API/web/worker/ajuste, mesmos três faciais e reabertura após inventário/saúde reconciliados. Preservar originais e recibos; falha/estado incerto não autoriza retry, downgrade, restore ou rollback automático. Reutilizar ensaio de restore existente enquanto seus cinco blobs/premissas permanecerem iguais. Scheduler/retention/dispatch continuam inativos; ativação posterior e operações financeiras têm aprovação própria.

Os seletores finais serão calculados a partir do SHA/bundle/inventário efetivamente revisados; hashes de ensaios anteriores não são autorização para a próxima janela. O acesso SSH atualmente usado nesta continuação é somente leitura. Revisão do pacote no GitHub não equivale a aprovação de migration/deploy.


## Preparação técnica e compatibilidade isolada — autorizada em 03/12/2026

Pacote47113186412 concluído/success e aprovado por conradodeita (id132176760) no ambiente global-backup-release (id28983507118); regra required_reviewers preservada. A aprovação foi autenticada diretamente nas APIs de política/revisões, sem aprová-la em nome do usuário.

Inventário somente leitura do SHA98319d94: proveniência HMAC dos modelos Nginx e hashes dos três arquivos ativos autenticados. Modelos da aplicação resolvidos/provados; três faciais e PostgreSQL originais saudáveis e com IDs/imagens/configuração conferidos. Comparação integral dos bindings de todos os containers antes/depois sem alterações. Nenhum arquivo escrito ou imagem importada no host.

Plano de manutenção, fingerprint: 47403f1560d4c9faaf5e54406041da9683c74222935aa437adf6353bae48e792
Candidata Nginx, SHA256: da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992
Raiz a provisionar: /var/lib/markina-gallery/b1-maintenance (atualmente ausente).
Cache a instalar: /var/lib/markina-gallery/b1-maintenance/bundles/c8514c1b07b19dad97e1534a24c2aa5f606f6402957986f772236bce3bd8289b.bundle
Objetos Git do alvo presentes no servidor: False

Escopo da autorização a solicitar, sem publicação: obter os objetos Git do SHA aprovado sem mudar checkout/arquivos da aplicação; criar raiz/contextos privados0700/0600 e instalar os modelos/recibos imutáveis pelo instalador já validado; copiar o bundle263439462bytes, verificar novamente seu hash e importar exclusivamente as quatro imagens pinadas; preparar o contexto da prova e despachar global-postgresql-compatibility na main aprovada. Não sobrescrever arquivos ou recibos anteriores. Conferir main/CI/aprovação do pacote, inventário e lock comum novamente antes de gravar; drift recusa a preparação.

O ensaio usará somente PostgreSQL temporário próprio e as três imagens faciais originais como probes, sem entrypoints de worker nem DB/Redis/fotos ativos. Até dois containers simultâneos (DB+um probe), limite configurado total1GiB/1CPU, networknone/sem portas/sem volumes persistentes. Migrations ocorrerão somente nesse banco sintético. Ao terminar, conferir/remover apenas recursos próprios por identidade e registrar cleanup; estado incerto preserva evidências e não permite força/retry. A execução dedicada mantém sua revisão humana obrigatória no GitHub e ficará aguardando essa revisão antes dos probes.

Porta/subdomínio ativos permanecem127.0.0.1:8080 e https://markina.pickyourpic.com.br; nenhuma porta/subdomínio novo. Nenhuma indisponibilidade planejada nesta preparação/prova, nenhum serviço existente parado/recriado, nenhuma manutenção503 ativada, migration no banco ativo, alteração de credenciais/configuração de backup ou publicação. Há consumo de disco para bundle/imagens e recursos limitados do ensaio; capacidade imediatamente anterior foi registrada e será revalidada antes da operação. Publicação e janela permanecem aprovação separada.

Após apresentação deste plano e pergunta explícita de autorização, proprietário respondeu Prossiga em03/12/2026. Autorização cobre a preparação técnica e o ensaio isolado acima, mantendo revisão GitHub própria antes dos probes. Publicação/migration no banco ativo permanecem fora deste escopo. Não derivar essa autorização somente de CI verde. Restam duas etapas operacionais: compatibilidade real (inclui esta preparação) e publicação protegida.


### Resultado da preparação autorizada

Preparação concluída no host; fingerprint47403f1560d4c9faaf5e54406041da9683c74222935aa437adf6353bae48e792, raiz/modelos/cache instalados e quatro imagens importadas. Todos os containers existentes mantiveram IDs/configuração. Nenhuma ativação503, deploy ou migration no banco ativo. Journal preparation-98319d94a4ab6211ff6408914f6163d5f3d6472c.json emphaseprepared. Não repetir instalador nem tratar a raiz como ausente.

Compatibilidade dedicada47120087838: contexto a1c54f24da65507ecf2bc442ee4263069666a7afcbe8b328e00d5e1ee016ad16, fingerprint 18b84f442d30ec6153d007bd3ff4716105ead03b25e0bbc57c9a05aa9e7efe59. Probes ainda não executados no recibo da preparação; workflow mantém revisão GitHub própria. O próximo passo é acompanhar essa execução após aprovação; não construir recibo de sucesso a partir do staging. Publicação só depois de compatibilidade real e janela/aprovação próprias.


## Candidata de correção do canal SSH — ainda não instalada

PR492/headfa3139ac43b5cea46daf0e79c703a8dd52c5e008; CI47125060039 pendente. As operações do host usarão production (mesmo reviewer132176760, com SSH já configurado); bundle continua global-backup-release. Não criar/copiar secrets nem modificar authorized_keys.

Inventário somente leitura: wrapper atual gitblobfae3629583a7df64d21920ed9b269a0bcc002899, SHA256db43195317c2427f87746bcc127122598f1c0d92b5dc4e64e9850f6b46c9f9f6, root:root0755; APP_SCRIPT_BLOB_SHA90e0b622d6bd5dd797348622facee016d38f2173. Bridge atual gitblobd687e7bbe1362bb06a77ba49420b06bba83ded9e, SHA2569b5f4fe7d7f85f995365290aebe68c0a654432c7eb3ad0927d07571d6c80dd48, root:root0755. Os dois blobs existem no Git local; fontes não foram inferidas por nome/tag.

A candidata acrescenta apenas dois pins B1, o opcode fechado e o ramo de execução pinada, preservando todos os bytes/pins anteriores por transformação reversível comprovada. Não instalar cegamente o wrapper inteiro da nova main: isso trocaria também o pin APP legado. Não atualizar o bridge ou outros canais nesta preparação. A composição oldbase+deltaB1 fica explícita no recibo, sem declarar que o wrapper instalado é o arquivo integral da main.

Candidata SHA256: 38ffefce979f651dfa7e0f990a060b1ea4cda9ed33664a8a71207fed898f325d
Candidata gitblob: a39524ad4c876885cc34efb5d70a596071b18b63
B1 launcher pin: c12ee63729fcfe73844ac9106eb9369800422d09
B1 caller pin: e5dc8ad654f1da0e533bd748cdc1f34820b9dbc1
Artefatos locais: C:/codex-data/temp/pyp-b1-wrapper-preserving-installed-channels.sh e pyp-b1-wrapper-candidate.json. Fonte B1 no commitfa3139ac; depois da integração, conferir que os mesmos blobs permanecem no SHA aprovado. Três regressões POSIX também passaram contra esta candidata composta. Teste somente leitura no servidor confirmou leitura HTTPS do launcher com pin c12ee63729fcfe73844ac9106eb9369800422d09 e git ls-remote de main; sem fetch/escrita. Não pressupor troca de credenciais.

Próxima aprovação operacional, somente após CI/main/bundle novos: snapshot privado imutável do wrapper atual, rechecagem de hashes/UID/modo, bash -n da candidata e troca atômica exclusivamente desse arquivo sob lock comum, com recibo e rollback anterior preservados. Nenhuma parada de serviço, porta/DNS/TLS, arquivo de chave ou outro helper é parte dessa troca. Qualquer drift recusa a instalação. Depois, preparar a nova unidade em namespace SHA próprio e despachar ensaio attempt1; preservar pacote/modelos/contexto98319d94 e execução47120087838. Essa lista é plano para revisão, não instalação realizada.


Unidade integrada376420b15a4ed8c214e7b7ceeb179e17ea38cf8e, CI main47131580554 em execução. Pins B1 da candidata38ffefce conferidos contra os blobs desse SHA integrado. Planejamento real somente leitura aprovou o namespace novo /var/lib/markina-gallery/b1-maintenance/da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992-376420b15a4ed8c214e7b7ceeb179e17ea38cf8e, ainda ausente, fingerprint 64a957d3f25377b596d5863e0da8a7d3d45bec854fe7a2a6d9c42bd74f92ab12; modelo/bind apontam ao nginx.conf da mesma versão. Diretório legado98319d94 preservado; todos os bindings de containers inalterados. Artefatos C:/codex-data/temp/pyp-b1-maintenance-plan-376420b1.py/result.json. Nenhuma instalação/escrita dessa nova unidade.


### Unidade376420b1 pronta para revisão operacional

Run47137305846: quatro gates automáticos success, revisão global-backup-release pendente na última consulta. BundleSHA256 b42edf67d98cb86a093a097ce6cab7c8b63adab21476bf817c39e6d87590e737; manifestoSHA256 bb323c01b608a709ee0ed44b55ef9d6e56e265b61521b6cf726e990e4b46b44c;250paths,263427097bytes. Quatro configs ARM64 e archive de somente quatro imagens/tags conferidos;753927509bytes somados de membros descomprimidos. Resolução Compose/prova efetiva dos quatro modelos passaram novamente com módulos pinados no Git376420b1. all_container_bindings_unchanged=true/host_files_written=false/host_images_imported=false para esta unidade.

Ações para aprovação: revisar exclusivamente o pacote47137305846 em global-backup-release; autorizar a extensão restrita B1 do wrapper (base/candidata e preservação exata dos canais legados descritas acima) e preparação do novo namespace com fingerprint64a957d3f25377b596d5863e0da8a7d3d45bec854fe7a2a6d9c42bd74f92ab12. Isso permite snapshot/recibo privado do wrapper e troca atômica somente desse arquivo, mantendo chaves e bridge atuais, copiar/verificar/importar as quatro imagens novas e registrar contexto/programas privados da prova em namespace próprio. Preservar cache/modelos/recibos98319d94 e imagens anteriores. Sem parada/recriação de serviços,503, migração de banco ativo ou deploy. Ensaios limitados1CPU/1GiB/networknone/sem portas, com nova revisão production do workflow antes de criar recursos. Publicação continua gate próprio.

Antes da escrita revalidar SHA main/CI/revisão do pacote, base wrapperdb43195317c2427f87746bcc127122598f1c0d92b5dc4e64e9850f6b46c9f9f6 e inventário. Nenhum arquivo de chave, secret GitHub, permissão SSH ou helper bridge é parte da atualização. Diante de drift/estado incerto, preservar e recusar. Não reutilizar autorização do pacote/contexto98319d94 como aprovação implícita desta alteração de acesso.


## Autorização e instalação376420b1

Proprietário respondeu explicitamente Autorizo a atualização restrita e o ensaio à pergunta sobre extensão B1, preparação376420b1 e teste limitado1CPU/1GiB. Pacote47137305846 concluído/success e revisão global-backup-release por132176760 conferidos. Sob lock comum, wrapperbase db431953 foi copiado para rollback privado e extensão composta38ffefce instalada atomicamente, root:root0755; bash-n e recusa real do comando arbitrário id aprovados. Bridge9b5f4fe7 e authorized_keys preservados, todos os bindings de containers iguais. Recibo/rollback em /var/lib/markina-gallery/b1-maintenance/support-376420b15a4ed8c214e7b7ceeb179e17ea38cf8e; recibo local pyp-b1-wrapper-installed-376420b1.json. Primeira invocação local recusou import por PYTHONPATH antes de SSH; corrigido somente o ambiente do operador local, sem mutação nessa tentativa.

Dry-run da nova unidade passou; aplicação posterior preparou namespace SHA próprio e importou quatro imagens376420b1, preservando legado98319d94. Plano64a957d3f25377b596d5863e0da8a7d3d45bec854fe7a2a6d9c42bd74f92ab12, contexto 11dcc22e83efdf8409088d410d7c21828424d26f8a7f46cfee45cab760760643, fingerprint compatibilidade f1d4cf1066249f487222bf6f04fb1826877ebcbcf9dec280b9ffbbe0144a706f. Journal preparation-376420b15a4ed8c214e7b7ceeb179e17ea38cf8e.json phaseprepared. Recibos/operação locais C:/codex-data/temp/pyp-b1-stage-376420b1.py/result.json; operador reutiliza módulos Git376420b1, guardas, namespace versionado e arquivos privados imutáveis. Não repetir instalador; qualquer retomada exige leitura dos recibos.

host_files_written=true/host_images_imported=true/all_container_bindings_unchanged=true/compatibility_executed=false. Nenhum503, parada/recriação de serviços, alteração de chaves/segredos, migration no banco ativo ou deploy. Workflow novo de compatibilidade47156451714 despachado main376420b1/contexto11dcc22e83efdf8409088d410d7c21828424d26f8a7f46cfee45cab760760643. Revisão agora é production, onde estão as configurações SSH existentes; aguardar a revisão própria antes dos probes. A execução antiga47120087838 continua falha e não foi rerun.

## Proposta de reconciliação dos peers históricos — revisão pendente

Compatibilidade real1cf2dddd/47174049602 passou e foi confirmada independentemente; cinco containers próprios ausentes e nove bindings ativos preservados. Resta uma etapa operacional (publicação), mas seu programa não pode ser preparado com o contrato atual: containers antigos de rollback, parados, conservam labels de api/writers. O observador pré-drenagem recusa todos como duplicatas.

Proposta concreta, ainda sem implementação: acrescentar inventário privado explícito dos IDs históricos ao contexto/fingerprint da drenagem. Cada registro deverá vincular binding integral, nome, restart count e estado parado conferidos; os mesmos IDs/bindings precisam constar nos peers exatos do plano de manutenção. Cada coleta conferirá presença, identidade/configuração e estado inalterados de todos os registros. Somente esses registros aprovados deixam de disputar a seleção dos seis writers/DB. Não filtrar apenas por exited, prefixo de nome ou idade; qualquer duplicata não inventariada ou histórico retomado/alterado/ausente recusa. Recursos de terceiros seguem preservados fora da seleção e protegidos pelo inventário global da manutenção.

Após revisão, alteração local limitada a observador, contexto da drenagem, loader e regressões correspondentes; nenhum novo endpoint, DB/schema, imagem facial, engine de backup ou política de créditos. Validação focada de aceitação do histórico aprovado e recusa de histórico retomado, config/identidade alterada, ausência e duplicata não inventariada/ativa, mantendo compatibilidade de contextos antigos sem exceção. Integrar pelo CI antes de preparar o programa do SHA final; não alterar pacotes/contextos já emitidos nem declarar cobertura de fonte diferente como prova nova. A preparação somente leitura já feita não autoriza staging, sinais, deploy ou migration ativa.

A janela posterior, sujeita a autorização separada do programa exato, continua: mesmo subdomínio markina.pickyourpic.com.br/127.0.0.1:8080, barreira503 temporária, drenagem comprovada dos seis writers, backup novo antes de0126→0133, substituição somente API/web/worker/ajuste, retomada dos mesmos faciais e reabertura somente após conferência. Preservar históricos/volumes, chaves, outros projetos, flags e recibos. Nenhuma duração garantida ou rollback automático após migration.

## Janela concreta final09ab49ed — aguardando autorização

Programa privado instalado/reconstituído: a1da817393cbf2f2703e749c2fa00291ecede58be2a8a521decac402312d958c; source09ab49edc55e5fadb1530b5f53e6f00e79bb1252, CI47182804784/bundle47193817726 verdes e aprovados. Compatibilidade47201233387 validada/cleanup independente; restore46916820161 reutilizado por blobs iguais. Journal prepared/zero tentativas;38históricos parados vinculados ao contexto/digest. Plano manutenção2602384d; candidata Nginxda38c89d. Evidências completas na validation.md.

Solicitar autorização para iniciar agora, sem horário/duração garantidos. Impacto limitado ao Pick your Pic em https://markina.pickyourpic.com.br, porta local127.0.0.1:8080; nenhuma nova porta/subdomínio. Troca restrita do Nginx para barreira503, drenagem dos seis writers sob guarda (ajuste legado só após contagens vazias), backup fresco verificado, migration expansiva0126→0133, substituição somente API/web/worker/preview-adjustment-worker e retomada das três imagens faciais originais compatíveis. Reabertura apenas após saúde/configuração/IDs e inventário final comprovados. A indisponibilidade dura a janela; não prometer zero downtime. Não interferir no proxy compartilhado, DNS/TLS/firewall, containers/volumes de terceiros ou38históricos. Preservar originais das quatro trocas para recuperação e manifests históricos intactos. Não modificar credenciais nem iniciar scheduler/retention/dispatch/conversão financeira. Antes de operar revalidar main/CI/programa/lock/runtime; drift recusa.

Falha após migration não autoriza downgrade, restore do banco ativo ou retry cego. Preservar journal/recibos e manutenção quando necessário; recuperação exige diagnóstico e plano específico. Autorização solicitada cobre execução única desse programa e conferência final, seguida da revisão obrigatória production da execução no GitHub; não abrange novos comportamentos/changes ou limpeza.

## Janela corrigida ba7e11f9 — autorização pendente

Substitui somente os seletores da janela anterior, sem repetir a unidade recusada: programa cd09e981829f644a9b30c8aef6c3bc3f2b023037bb5af7ecdf69208e265af757, source ba7e11f951fc6ab517188404c1e1821fdb9c0d6a, candidata Nginxda38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992, plano28d127cc. CI47211165977, bundle47215929533 e compatibilidade47217963908 aprovados; loader prepared/zero tentativas. Correção exclusiva de leitura do probe, validada sinteticamente, sem chmod/chown das fontes ou mudança das capacidades do Nginx ativo.

Solicitar autorização para execução única agora: manutenção temporária503 em markina.pickyourpic.com.br/127.0.0.1:8080, drenagem guardada dos seis writers, backup novo antes da migration0126→0133, substituição somente API/web/worker/ajuste, retomada dos mesmos faciais e reabertura após saúde/IDs/configuração/peers conferidos. Sem duração garantida; falha não autoriza rollback, restore ativo ou repetição automática. Preservar originais,38históricos, probe recusado, fotos, volumes, credenciais e outros projetos. Sem portas/DNS/TLS novos, sem ativar scheduler/retention/dispatch ou conversão financeira. Runtime/main/CI/lock e seletor exato revalidados antes de operar. Revisão production do GitHub permanece gate próprio após autorização.

## Recuperação emergente de roteamento após47221253430 — aguardando autorização

Situação comprovada: Nginx384ab262 saudável em manutenção503, oito serviços ativos além dele preservados, DBschema0126. Programa cd09e981 recusado antes da drenagem/migration. Comparação pós-recriação recusou somente host.MaskedPaths; modelo/bytes da candidata aprovados. Plano readonly aprovado: C:/codex-data/temp/pyp-b1-recovery-47221253430-plan.json.

Proposta concreta: reabrir somente markina.pickyourpic.com.br/127.0.0.1:8080, recriando exclusivamente esse Nginx com original.compose.json privado comprovado do diretório candidatehash-ba7e11f9, hashda1f66c44dbdfc3b5ab66ec52674a1afa01f96f35cae4f18228fee7a6d781dbd, mesma imagem96868d9f. Sob lock e inventário revalidado, parar graciosamente só o ID384ab262, exigir exit0/semOOM, usar Compose -p markina-gallery --project-directory /opt/markina-gallery -f <modelo privado> up -d --no-deps --no-build --pull never --force-recreate nginx. Sem compose down, mudança de fontes/secrets, DB, API/workers, faciais ou terceiros. Preservar proteção MaskedPaths corrente do Docker, sem forçar valor antigo. Breve indisponibilidade na recriação; conferir modelo original/bytes/binds/saúde/redes/portas/peers e HTTP200 local/público. Escrever recibo próprio antes/depois, preservar journals recusados; sem retry/restore/downgrade/limpeza automáticos. Execução requer autorização explícita de recuperação, pois janela anterior vedou rollback automático. Após recuperar, corrigir comparação apenas em desenvolvimento e propor nova publicação futura separada.

Recuperação autorizada e concluída: novo Nginx696e5fe331726c26055e8aae4b8b2c291039b3c97b9724c792a491995d6bc526, binding26164c22626db0827d1b3d05f8e7bd86414561c5de06b69fb8ca3864d9e3c647, modelo original e mesma imagem; HTTP200 local/público e schema0126 conferidos, demais peers preservados. Recibo privado recovery-original-nginx-47221253430.json recovered_verified. Não repetir. Planos/janelas anteriores obsoletos pelo ID/binding novo e journals recusados; publicação continua bloqueada até correção/inventário/proveniência/CI e nova aprovação exata. Nenhuma autorização adicional de publicação decorre da recuperação.

## Janela pós-recuperação fd6bd84c — aguardando autorização específica

Programa f04d2767a9a407886ae2c6e7e8b04850d02493135375f8c64b4372f30c860d5d, sourcefd6bd84c9cddd342caeae3f4be585150e01495bf, candidata da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992, plano09e9c83d. Base atual Nginx recuperado696e5fe3/binding26164c22, schema0126. CI47227359529/bundle47231274034/compatibilidade47232703667 aprovados, programa prepared/zero tentativas/38históricos. _verify atual e HTTP200 local/público passaram em leitura; fonteGit contém correções do probeDAC e ordenação MaskedPaths. Programas anteriores continuam recusados/imutáveis, sem retry.

Solicitar execução única agora com manutenção503 em markina.pickyourpic.com.br/127.0.0.1:8080, drenagem guardada dos seis writers, backup novo verificado antes de migration0126→0133, troca somente API/web/worker/ajuste, retomada das três imagens faciais originais e reabertura após saúde/IDs/configuração/peers comprovados. Preservar históricos/probes/fotos/volumes/segredos/terceiros, sem novas portas/DNS/TLS e sem ativar scheduler/retention/dispatch. Duração não garantida; falha não autoriza retry/restore/downgrade/rollback automático. Autorização específica e revisão production do workflow continuam obrigatórias. Revalidar main/CI/programa/lock/runtime antes de operar. Evidência completa e recibos na validation.md.

## Run 47277042124 falhou antes da migration e foi recuperado

O programa de SHA `8c507886335160182295655e4c20ac3288296c96` não pode ser repetido. O único writer parado foi a API, e a manutenção temporária do Nginx foi revertida usando o Compose original protegido. O serviço está restaurado, schema permanece em `20261113_0126`, sem backup/migration e sem alteração dos demais peers. O novo executor precisa incluir a correção registrada em `validation.md`: na drenagem, validar binding/modelo/bytes/HTTP sem reexecutar `nginx -t` contra o upstream API parado; nova janela só com SHA e pacote aprovados após esse fix.
