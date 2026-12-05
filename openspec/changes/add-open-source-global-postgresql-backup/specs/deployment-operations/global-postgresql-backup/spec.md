# Spec Delta

## Purpose

Define o comportamento de cópia cifrada e recuperação verificável do PostgreSQL global do Pick-your-Pic, separado dos bytes de mídia e dos provedores de arquivo frio.

## ADDED Requirements

### Requirement: Cópia global coerente do PostgreSQL
O sistema SHALL criar snapshots consistentes da base PostgreSQL da aplicação, incluindo dados e relações de todos os fotógrafos. A cópia MUST NOT ser apresentada como cópia dos bytes de mídia ou dos arquivos de segredo do host.

#### Scenario: Snapshot global concluído
- **WHEN** uma cópia é concluída
- **THEN** o recibo identifica um ponto consistente da base global e não afirma que fotos, volumes de mídia ou arquivos `.env` foram copiados

### Requirement: Repositório global cifrado e isolado
Antes de sair do host, o conteúdo da cópia SHALL ser cifrado. Repositório, identidade, raiz e chave do backup PostgreSQL SHALL permanecer separados dos usados para arquivo frio de mídia e SHALL NOT depender de credenciais do Google Workspace aposentado.

#### Scenario: Publicação cifrada
- **WHEN** dados da cópia são enviados ao destino configurado
- **THEN** o payload do dump não sai em claro e falhas de configuração ou de autorização não expõem dump, chave ou segredo

### Requirement: Estado de cópia validado
O sistema SHALL distinguir cópia em execução, concluída, validada, falha e estado desconhecido. Somente uma cópia com evidência íntegra SHALL ser apresentada como validada ou elegível para retenção.

#### Scenario: Resultado remoto incerto
- **WHEN** o processo termina sem confirmação verificável do destino ou da integridade
- **THEN** o estado permanece desconhecido ou indisponível e a cópia não é tratada como validada

### Requirement: Recibos de backup preservados em inventários e reset
O registro global de tentativas `global_postgresql_backup_run` SHALL ser preservado pelas políticas existentes de inventário de limpeza e reset do proprietário. O reset MUST manter essas evidências sem expor linhas, IDs, snapshots ou erros no resumo e MUST NOT consultar nem alterar o repositório Restic/Rclone.

#### Scenario: Inventário e reset mantêm o histórico global
- **WHEN** as políticas de manutenção inspecionam o banco ou executam o reset permitido
- **THEN** o inventário conta `global_postgresql_backup_run` como preservado e o reset mantém os recibos existentes, sem disparar backup, restore, consulta remota ou remoção de snapshot

### Requirement: Recibo de backup tem propriedade global
`global_postgresql_backup_run` SHALL permanecer propriedade global do proprietário e MUST NOT receber `tenant_id` fictício. Sua consulta continua restrita ao Console do proprietário.

#### Scenario: Catálogo mantém o recibo fora do escopo tenant
- **WHEN** a migration e os modelos classificam `global_postgresql_backup_run` no esquema de propriedade
- **THEN** a tabela permanece global e sem coluna `tenant_id`, sem alterar o escopo de autorização do Console

### Requirement: Downgrade do recibo global sem corrida
Os downgrades `0127` e `0128` SHALL adquirir `ACCESS EXCLUSIVE NOWAIT` sobre `global_postgresql_backup_run` antes de consultar histórico. Se o lock falhar, ou se houver recibos/histórico de retenção não-default, SHALL abortar antes de DDL destrutivo.

#### Scenario: Lock da tabela indisponível
- **WHEN** uma transação concorrente mantém um lock incompatível sobre `global_postgresql_backup_run`
- **THEN** o downgrade falha imediatamente, sem consultar o histórico nem remover a tabela ou seus dados

#### Scenario: Histórico global presente
- **WHEN** o lock exclusivo foi adquirido e há ao menos um recibo global
- **THEN** o downgrade é recusado e preserva a tabela e os recibos

### Requirement: Ledger de operações global preservado
`global_postgresql_backup_operation` SHALL ser classificado como estado global do proprietário, sem `tenant_id`, e preservado nas políticas existentes de inventário de limpeza e reset do proprietário.

#### Scenario: Limpeza preserva operações manuais
- **WHEN** as políticas permitidas de limpeza ou reset inspecionam o schema
- **THEN** classificam o ledger global como preservado e não apagam operações/auditoria necessárias à recuperação

### Requirement: Recuperação global isolada
O sistema SHALL restaurar uma cópia em alvo isolado e verificar sua integridade antes de apresentar a recuperação como validada. A recuperação MUST NOT substituir automaticamente o banco ativo.

#### Scenario: Restauração isolada aprovada
- **WHEN** uma cópia selecionada é restaurada e a verificação definida passa
- **THEN** o resultado registra o alvo isolado, a cópia de origem e a evidência de verificação sem modificar o banco ativo

### Requirement: Seleção offline da cópia global validada
A operação de restore allowlisted na ponte protegida SHALL localizar a cópia validada sem consultar o banco da aplicação. O backup SHALL persistir, após readback íntegro, um marcador operacional sanitizado fora do repositório Restic; o marcador SHALL conter ID do snapshot, nome fixo do archive, tamanho e SHA-256.

#### Scenario: Última cópia global sem marcador válido
- **WHEN** o snapshot global mais recente não corresponde ao marcador validado ou o readback/checksum falha
- **THEN** a recuperação falha sem fallback para snapshot anterior e sem apresentar sucesso

### Requirement: Fonte fixa da configuração de recuperação
A operação protegida SHALL ler a configuração PostgreSQL/Restic/Rclone somente dos arquivos fixos root-only sob `/etc/pyp-global-postgresql-backup/`. O fluxo MUST NOT aceitar caminho, remote, senha ou snapshot em inputs nem usar GitHub Environment secrets para esses dados.

#### Scenario: Configuração ausente ou com permissões inseguras
- **WHEN** qualquer arquivo fixo estiver ausente, for link, tiver owner/mode/link count inesperado ou não passar pela validação da configuração
- **THEN** a operação falha com código sanitizado antes de acessar o repositório, sem fallback para outra fonte ou snapshot

### Requirement: Permissões da configuração de recuperação
O diretório fixo SHALL ser `root:root` com modo `0700`; `repository`, `restic-password` e `rclone.conf` SHALL ser arquivos regulares `root:root` com modo `0600`, sem links simbólicos ou hard links. `GLOBAL_POSTGRESQL_BACKUP_CODE_ROOT` SHALL ser fixo em `/opt/markina-gallery`.

#### Scenario: Metadata insegura
- **WHEN** diretório ou arquivo tiver owner, modo, tipo ou quantidade de hard links diferente do contrato
- **THEN** a operação falha com código sanitizado antes de acessar o repositório e sem fallback para outra fonte

### Requirement: Execução e limpeza pelo canal protegido existente
A recuperação SHALL usar operação allowlisted em `.github/workflows/production-app-compose-bridge-install.yml`, preservando validação da `main`, CI do SHA exato, aprovação do environment `production`, SSH fixo e helper pinado. O workflow SHALL executar um cleanup remoto `always()` limitado ao mesmo `GITHUB_RUN_ID` e `GITHUB_RUN_ATTEMPT`, sem input manual de identidade/caminho/alvo; o cleanup SHALL ser idempotente e confirmar ausência.

#### Scenario: Falha, cancelamento ou cleanup primário incompleto
- **WHEN** a execução principal falha, é cancelada ou não confirma o cleanup
- **THEN** a etapa `always()` tenta novamente o cleanup somente para a identidade dessa execução e o canal apresenta apenas recibo/código de resultado sanitizado

#### Scenario: main avança antes do cleanup de segurança
- **WHEN** o restore foi iniciado por um SHA de `main` com CI exata aprovada e `main` avança antes da chamada `always()` de cleanup
- **THEN** somente o cleanup pode usar esse SHA se ele ainda for ancestral do `main` atual; restore nunca aceita um SHA ancestral ou uma execução fora do mesmo run/attempt

### Requirement: Dependências do restore vinculadas ao SHA aprovado
A ponte SHALL carregar o helper, a engine PostgreSQL e o lock de ferramentas como blobs do mesmo SHA aprovado pela CI. Código do checkout mutável MUST NOT substituir essas fontes; import local fora dos blobs SHALL falhar fechado.

#### Scenario: Checkout do host diverge do SHA aprovado
- **WHEN** o código local de restore difere do conteúdo versionado no SHA aprovado
- **THEN** a operação usa somente os blobs daquele SHA ou falha antes de acessar o repositório

### Requirement: Alvo isolado efêmero com cleanup verificado
O restore SHALL usar somente PostgreSQL temporário sem rede, porta publicada, volume/mount preexistente, conexão ao banco ativo ou worker. Todas as chamadas Docker SHALL fixar o socket local `unix:///var/run/docker.sock` e MUST NOT herdar `DOCKER_HOST`/`DOCKER_CONTEXT` remotos. Após sucesso, falha ou cancelamento, SHALL remover imediatamente os recursos e recibos temporários próprios e verificar sua ausência; sem prova de cleanup, o workflow falha fechado.

#### Scenario: Cleanup após erro ou cancelamento
- **WHEN** uma etapa do restore falha ou o workflow é cancelado
- **THEN** o canal tenta cleanup delimitado pela identidade da execução e registra somente resultado sanitizado; recursos não identificáveis impedem ensaio no host

#### Scenario: Contexto Docker remoto herdado
- **WHEN** o ambiente contém um contexto/endpoint Docker remoto ou o socket local não está disponível
- **THEN** o helper força o socket local, não consulta o daemon remoto e falha sanitizado antes de criar ou remover containers se não puder acessar o socket fixo

### Requirement: Recibo operacional mínimo da recuperação
O workflow SHALL preservar o recibo operacional sanitizado fora do banco da aplicação e SHALL enviar a mesma projeção allowlisted ao callback OIDC vinculado à operação. O ledger da aplicação MAY guardar somente essa projeção verificada para leitura local pelo Console. MUST NOT persistir dump, dados restaurados, stdout/stderr bruto, credenciais, token OIDC ou recibos temporários de ensaio.

#### Scenario: Restore isolado concluído
- **WHEN** a validação termina e os recursos temporários foram removidos
- **THEN** permanece somente o registro operacional mínimo da execução e não há alvo PostgreSQL de teste

### Requirement: Recibo de restore identifica snapshot, archive e alvo
Um recibo `validated` SHALL incluir `snapshot_id`, instante de criação UTC do snapshot, SHA-256/tamanho do archive, identidade determinística do alvo, início/fim UTC, duração, versão/schema verificados e cleanup `verified`. Recibos `failed`/`unknown` podem conter dados parciais; nenhum recibo inclui ID bruto do Docker, caminhos, dados restaurados, saída de processo ou segredos.

#### Scenario: Restore validado com evidência sanitizada
- **WHEN** o restore isolado confirma integralmente o snapshot e remove o alvo próprio
- **THEN** o recibo contém a referência/instante do snapshot, hash/tamanho do archive, nome determinístico do alvo e tempos/resultados validados, sem identidade bruta do container ou conteúdo do banco

### Requirement: Limpeza do ensaio preserva runtime operacional
A limpeza de um ensaio SHALL remover os artefatos temporários da execução e SHALL preservar os componentes e recibos operacionais de backup necessários ao serviço.

#### Scenario: Ensaio fechado após restore isolado
- **WHEN** o resultado sanitizado foi registrado e a execução de teste foi encerrada
- **THEN** os recursos/recibos temporários próprios estão ausentes e o runtime/ledger operacional de backup permanece intacto

### Requirement: Promoção para produção protegida
Substituir ou promover o banco global de produção SHALL exigir inventário atualizado, backup validado do estado atual, plano de manutenção/rollback e autorização operacional específica do proprietário, separada da ação de iniciar ou validar uma cópia. Somente o proprietário SHALL iniciar e confirmar a promoção; restore isolado SHALL NOT promover automaticamente.

#### Scenario: Promoção sem gate operacional
- **WHEN** uma recuperação validada ainda não tem autorização específica de produção
- **THEN** o sistema preserva o banco ativo, remove o alvo temporário após os checks e mantém apenas o recibo operacional sanitizado

### Requirement: Ponto de recuperação e escritas posteriores explícitos
O sistema SHALL registrar o instante do snapshot usado na recuperação. Escritas posteriores ao snapshot SHALL NOT ser mescladas ou reaplicadas por suposição. Uma promoção futura SHALL exigir modo de manutenção e aceitação explícita do proprietário para o intervalo de perda de dados correspondente ao RPO.

#### Scenario: Escritas após o snapshot sem reconciliação aprovada
- **WHEN** há escritas posteriores ao snapshot e ainda não existe aceitação explícita do intervalo RPO
- **THEN** a promoção falha fechada sem alterar o banco ativo e sem tentar mesclar essas escritas

### Requirement: Compatibilidade de schema e rollback sem downgrade
A recuperação/promoção SHALL usar imagem e aplicação compatíveis com a versão PostgreSQL e schema/Alembic do snapshot; SHALL NOT executar downgrade de schema. O rollback SHALL ser validado em alvo isolado antes de qualquer promoção.

#### Scenario: Candidato exige downgrade ou rollback não validado
- **WHEN** o candidato não é compatível com o snapshot ou o rollback isolado não foi validado
- **THEN** a promoção não é disponibilizada e o banco ativo permanece inalterado

### Requirement: Retenção sem descarte prematuro
Para o backup global PostgreSQL, o sistema SHALL manter somente o snapshot mais recente após validação e recibo durável. MUST NOT esquecer nem podar snapshots antes dessa confirmação. Cada recibo SHALL persistir `retention_status` (`unknown`, `pending`, `complete` ou `failed`); `pending` precede qualquer remoção e `complete` exige confirmação final do único alvo restante. A política é diária, separada da mídia fria, e não define RPO/RTO.

#### Scenario: Nova cópia global validada
- **WHEN** o snapshot recém-criado foi relido integralmente, seu hash/tamanho conferem e o recibo durável está `validated`
- **THEN** o sistema confirma que esse ID permanece no repositório e remove somente snapshots globais PostgreSQL anteriores, preservando o novo snapshot

#### Scenario: Cópia nova falha ou fica incerta
- **WHEN** criação, readback, verificação ou persistência do recibo falha ou termina incerta
- **THEN** o sistema não executa `forget` nem `prune` e preserva a última cópia global validada

#### Scenario: Retenção falha ou não pode ser confirmada
- **WHEN** a remoção de snapshots anteriores ou sua verificação pós-operação falha
- **THEN** o sistema mantém o snapshot recém-validado quando ele continua verificável, persiste `retention_status=failed` e um código sanitizado de retenção; se o snapshot validado não puder mais ser confirmado, o status da cópia passa a desconhecido

#### Scenario: Processo interrompido durante a retenção
- **WHEN** o processo é interrompido depois do recibo validado e antes da confirmação final da retenção
- **THEN** o recibo permanece com `retention_status=pending`, sem apresentar a retenção como concluída

#### Scenario: Outro conjunto de snapshots no repositório
- **WHEN** a listagem encontra snapshots sem a identidade exclusiva `global-postgresql` ou o alvo validado não pode ser identificado sem ambiguidade
- **THEN** o sistema falha fechado sem remover snapshots

### Requirement: Separação por identidade de provider de mídia
O backup e a restauração PostgreSQL SHALL preservar referências e metadados de mídia, incluindo a identidade de provider presente no catálogo, sem migrar, converter ou excluir objetos remotos. Drive legado permanece no Drive; novos objetos Rclone de mídia têm identidade explícita conforme o contrato de armazenamento de mídia.

#### Scenario: Restauração do catálogo com mídia em providers distintos
- **WHEN** a base global é restaurada e contém referências a objetos Drive existentes e objetos Rclone novos
- **THEN** as referências mantêm suas identidades originais e nenhum objeto remoto é movido, convertido ou excluído pela recuperação do banco

### Requirement: Retomada controlada após restauração
A restauração global MUST NOT reproduzir automaticamente mensagens ou efeitos externos. Workers SHALL permanecer pausados até que filas e operações duráveis afetadas sejam reconciliadas.

#### Scenario: Fila não incluída na cópia
- **WHEN** o PostgreSQL é restaurado sem o estado Redis correspondente
- **THEN** a aplicação não reexecuta operações de mídia ou cobrança e exige reconciliação antes de liberar workers

### Requirement: Agendamento diário protegido e desligado por padrão
O worker existente SHALL tentar uma cópia global no máximo uma vez por data UTC, somente depois das tarefas/filas de maior prioridade. O agendamento MUST permanecer desabilitado salvo configuração explícita `GLOBAL_POSTGRESQL_BACKUP_ENABLED=true`. A reivindicação SHALL ser protegida por chave única por data e advisory lock de sessão PostgreSQL; uma execução interrompida ou com resultado remoto incerto MUST ser registrada como `unknown` e não repetida na mesma data.

#### Scenario: Configuração ausente ou desligada
- **WHEN** `GLOBAL_POSTGRESQL_BACKUP_ENABLED` estiver ausente ou não for `true`
- **THEN** o worker não reivindica uma execução, não chama Restic/Rclone e não grava um recibo

#### Scenario: Workers concorrentes no mesmo dia
- **WHEN** mais de um worker chega à etapa diária ao mesmo tempo
- **THEN** somente um adquire o advisory lock e reivindica a data; os demais não iniciam uma segunda cópia

#### Scenario: Execução interrompida ou incerta
- **WHEN** uma linha diária permanecer `running` após a retomada do lock, ou uma cópia iniciada não produzir recibo validado
- **THEN** o estado passa a `unknown`, erros permanecem sanitizados e não há nova tentativa automática nesse dia

#### Scenario: Worker tem trabalho prioritário
- **WHEN** uma fila/tarefa existente do worker indica trabalho
- **THEN** a tentativa diária permanece como última operação de menor prioridade no ciclo

### Requirement: Ledger global idempotente de handoff
As ações fixas de handoff SHALL usar ledger global separado do ledger de pedidos e do recibo diário, sem `tenant_id`. O worker SHALL reivindicar cada solicitação condicionalmente. Reenvio do mesmo ator/ação/chave de idempotência SHALL retornar o registro existente.

#### Scenario: Solicitação duplicada
- **WHEN** o mesmo ator reenvia a mesma ação com a mesma chave idempotente
- **THEN** o backend retorna o registro existente sem criar execução ou efeito externo duplicado

#### Scenario: Workers concorrentes
- **WHEN** dois workers tentam reivindicar a mesma solicitação pendente
- **THEN** somente um altera o estado de `requested` para `running` e executa a ação

### Requirement: Estados terminais de operações globais
O ledger SHALL aceitar somente `requested`, `running`, `validated`, `failed`, `unknown` e `unavailable`, com códigos de erro sanitizados. `unknown` MUST NOT repetir automaticamente; uma nova tentativa explícita SHALL usar ID próprio e manter vínculo ao resultado anterior.

#### Scenario: Ação termina em estado incerto
- **WHEN** a confirmação de uma ação se perde após o início do subprocesso
- **THEN** o recibo permanece `unknown`, nenhuma repetição automática ocorre e nova solicitação exige ação explícita com ID próprio

#### Scenario: Restauração manual isolada
- **WHEN** `prepare_restore` restaura a cópia validada mais recente
- **THEN** usa somente o alvo isolado fixo e não altera nem aponta a aplicação ao banco ativo

#### Scenario: Alvo isolado indisponível
- **WHEN** o worker recebe `prepare_restore` sem um alvo isolado fixo, provisionado e verificável
- **THEN** registra `unavailable` com código sanitizado, não inicia subprocesso e mantém o banco ativo intacto

### Requirement: Inventário de capacidade pelo canal protegido
A operação de capacidade SHALL ser manual e allowlisted no canal protegido existente, somente em `main` com CI verde do SHA exato e environment de produção aprovado. MUST NOT receber alvo/credencial nem criar, reiniciar, reservar ou remover recursos.

#### Scenario: Coletar capacidade no canal protegido
- **WHEN** o proprietário executa o modo allowlisted de inventário a partir de `main`, com evidência de CI do SHA exato e environment aprovado
- **THEN** o modo coleta informações sem mutação, sem executar ensaio temporário e sem receber caminho, alvo, fingerprint de aprovação ou recibo

### Requirement: Métricas de capacidade do host e PostgreSQL
O inventário SHALL registrar instante UTC, SHA e fingerprint; CPU/carga e memória; bytes/inodes disponíveis no Docker root; contagens agregadas de containers, volumes e redes; portas em uso; e saúde/versão do serviço `markina-gallery/db`.

#### Scenario: Inventário de host e PostgreSQL
- **WHEN** as fontes fixas de host, Docker e PostgreSQL retornam medições válidas
- **THEN** o resumo lista estados de container, portas publicadas e TCP/UDP sem IP/processo, além de health e `SHOW server_version` do PostgreSQL

#### Scenario: Docker agrupa portas publicadas em intervalos
- **WHEN** a representação de portas publicada pelo Docker contém intervalos numéricos válidos e de mesma cardinalidade no host e container
- **THEN** o inventário SHALL incluir cada porta do host uma única vez, sem endereços; limites fora de 1–65535, intervalos invertidos ou cardinalidades diferentes SHALL produzir erro sanitizado

### Requirement: Vinculação do inventário ao Docker local
Antes de consultar recursos Docker, o inventário SHALL validar sem expor o endpoint que `default` aponta para `unix:///var/run/docker.sock`. Cada consulta ao daemon SHALL fixar esse socket com `--host`; endpoints remotos MUST ser recusados.

#### Scenario: Contexto Docker remoto
- **WHEN** o endpoint configurado de `default` não é o socket local fixo
- **THEN** a operação falha com código sanitizado antes de consultar recursos Docker e não imprime endpoint, configuração ou credencial

### Requirement: Resumo de capacidade sanitizado e não aprovador
A saída SHALL incluir somente métricas allowlisted, sem nomes/IDs de recursos, caminhos, ambiente/configuração, logs, credenciais ou linhas de negócio. MUST distinguir coleta completa/parcial e manter avaliação `review_required`; nunca aprova suficiência automaticamente.

#### Scenario: Uma medição obrigatória está indisponível
- **WHEN** Docker, filesystem, portas ou PostgreSQL não fornecem uma medição válida
- **THEN** o inventário marca completude parcial ou retorna erro sanitizado, não transforma ausência em zero nem apresenta prontidão para ensaio


### Requirement: Despacho fixo do restore ligado ao ledger
O worker SHALL despachar `prepare_restore` somente de operação persistida de `PlatformOwner`, por GitHub App restrita ao repositório com `Actions:write`, workflow fixo e `refs/heads/main`. SHALL vincular o run e primeiro attempt retornados à mesma operação antes de terminalizá-la; inputs fora da allowlist MUST NOT ser enviados.

#### Scenario: Configuração de despacho ausente
- **WHEN** o worker reivindica `prepare_restore` sem configuração válida da GitHub App
- **THEN** encerra `unavailable` sem chamada externa e sem executar restore

#### Scenario: Resposta incerta ao disparar workflow
- **WHEN** o dispatch pode ter sido aceito, mas o worker não recebe confirmação vinculável
- **THEN** a operação termina `unknown`, não cria outro run automaticamente e preserva o UUID para reconciliação posterior

#### Scenario: Rejeição explícita ou parâmetro fora da allowlist
- **WHEN** GitHub rejeita explicitamente o dispatch, ou o pedido contém workflow, ref ou input fora da allowlist
- **THEN** a operação termina `failed` sem enviar parâmetro arbitrário; `unknown` nunca é despachado novamente automaticamente

### Requirement: Callback OIDC e recibo de restore vinculados
O workflow SHALL enviar o resultado sanitizado após tentar cleanup. A API SHALL validar assinatura OIDC e identidade contra o run persistido. O ledger MAY persistir somente projeção allowlisted; recibo inválido, conflito ou cleanup não verificado MUST NOT indicar sucesso.

#### Scenario: Claims OIDC correspondem ao dispatch persistido
- **WHEN** o callback apresenta issuer, audience, repository, ref `refs/heads/main`, caminho/SHA do workflow, environment `production`, `run_id` e `run_attempt` iguais aos valores autorizados e vinculados
- **THEN** a API pode validar a identidade e continuar a validação do recibo depois do cleanup

#### Scenario: Callback válido após cleanup
- **WHEN** o workflow protegido envia o recibo completo e cleanup verificado com claims correspondentes ao run vinculado
- **THEN** a API persiste a projeção sanitizada e marca a operação `validated`

#### Scenario: Callback repetido ou conflitante
- **WHEN** o mesmo run/attempt envia novamente o mesmo recibo, ou tenta enviar conteúdo diferente
- **THEN** o replay idêntico não cria efeito adicional; conteúdo conflitante é rejeitado e não mantém nem cria sucesso

#### Scenario: Cleanup ou recibo não confirmado
- **WHEN** o recibo está ausente/incompleto ou o cleanup não foi verificado
- **THEN** a operação permanece `unknown` ou `failed`, sem estado `validated`

#### Scenario: Callback ausente ou verificação falha
- **WHEN** o callback não chega, a identidade não corresponde, o recibo está incompleto ou o cleanup não foi verificado
- **THEN** o Console não exibe sucesso; a operação fica `unknown`, `failed` ou `unavailable` com erro sanitizado e sem redespacho automático

### Requirement: Recuperação PostgreSQL individualizada por tenant antes da abertura comercial
Antes da abertura comercial, a solução SHALL permitir recuperar dados PostgreSQL de um tenant do snapshot global sem substituir dados dos demais. Seleção/restauração de mídia fria pertence à change `add-gallery-media-archive` (#441) e MUST NOT ser selector do archive PostgreSQL. Esta requirement não autoriza escrita no banco ativo nem presume merge.

#### Scenario: O snapshot disponível contém somente a base global inteira
- **WHEN** não existe caminho validado que recupere o tenant solicitado do snapshot global
- **THEN** a operação não declara recuperação individualizada disponível nem sucesso e não altera dados de outro tenant

#### Scenario: Fixture sintética comprova recuperação de um tenant
- **WHEN** a implementação futura recupera um tenant de uma fixture PostgreSQL global com múltiplos tenants
- **THEN** os dados do tenant solicitado são recuperados e os dados dos demais tenants permanecem idênticos

#### Scenario: Relação ou dependência compartilhada sem política
- **WHEN** a seleção encontra tabela/FK sem classificação, linha compartilhada sem política de inclusão, referência cruzada entre tenants ou carga cuja integridade FK não possa ser validada
- **THEN** a recuperação permanece indisponível/sem sucesso, a fonte global não é alterada e nenhuma escrita é feita no banco ativo

#### Scenario: Schema migrado com relações de pertencimento verificadas pela recuperação
- **WHEN** o source e o target expõem exatamente o inventário conhecido da revisão `20261130_0131`
- **THEN** a recuperação SHALL verificar as três referências de pertencimento sem FK física antes do commit do target, abortando integralmente em caso de inconsistência e rejeitando outras diferenças de inventário

#### Scenario: Aviso tardio de resultado incerto após recibo seletivo validado
- **WHEN** o mesmo workflow autenticado envia somente `outcome=unknown` após a persistência de recibo seletivo íntegro e validado
- **THEN** o sistema SHALL preservar o sucesso e seu vínculo, tratando o aviso como replay; recibos conflitantes ou malformados continuam sujeitos à invalidação conservadora

#### Scenario: Paleta tenant-scoped em schema aditivo após B1
- **WHEN** snapshot e cópia corrente descartáveis usam a revisão `20261204_0134` com a coluna allowlisted de paleta e as mesmas três relações suplementares conhecidas
- **THEN** a recuperação SHALL preservar a paleta do Tenant recuperado conforme o snapshot, manter os demais dados e Tenants da cópia corrente e continuar recusando divergências de schema ou relações não classificadas

### Requirement: Bootstrap protegido sem dependência do Console

A operação protegida de restore global SHALL aceitar operation_id vazio para ensaio independente da aplicação, preservando main, CI do SHA exato, aprovação production, fontes pinadas, alvo isolado e cleanup always. Um identificador informado MUST ser UUID válido e exigir o callback OIDC vinculado; sem identificador, o workflow SHALL omitir somente o callback e conservar recibo e resultado de cleanup. Nenhum UUID ou registro fictício SHALL ser criado para satisfazer o bootstrap.

#### Scenario: Aplicação ainda sem ledger publicado
- **WHEN** o proprietário aprova a operação protegida sem operation_id
- **THEN** o restore e cleanup usam a identidade real do run/attempt, produzem recibo sanitizado e não consultam nem escrevem no banco ativo ou no Console

#### Scenario: Restore solicitado pelo Console
- **WHEN** operation_id é informado e válido
- **THEN** o callback OIDC continua obrigatório após cleanup e deve corresponder ao vínculo persistido

#### Scenario: Identificador inválido
- **WHEN** operation_id é informado com formato inválido
- **THEN** a operação é recusada antes de qualquer execução remota

### Requirement: Releitura integral independente da listagem do archive

A verificação SHALL drenar integralmente o dump decifrado do Restic e conferir hash/tamanho com o dump original mesmo quando pg_restore --list encerra antecipadamente após ler cabeçalho/TOC. Um pipe encerrado por esse consumidor não SHALL interromper a drenagem. Retorno não zero de qualquer processo ou divergência de conteúdo MUST impedir validação.

#### Scenario: Listagem encerra antes do último bloco de dados
- **WHEN** pg_restore --list encerra com sucesso antes de consumir todos os bytes
- **THEN** a verificação continua até EOF do Restic e confere hash/tamanho completos sem aguardar um produtor bloqueado por pipe cheio

#### Scenario: Listagem rejeita o archive
- **WHEN** pg_restore --list encerra com retorno não zero
- **THEN** a cópia não é marcada como validada mesmo que todos os bytes tenham sido relidos

### Requirement: Identidade completa dos recursos temporários de restore

A descoberta dos containers temporários SHALL solicitar IDs completos de64hex à CLI Docker usando --no-trunc e filtros de run/attempt. IDs abreviados ou ambíguos MUST ser recusados; cleanup SHALL manter as inspeções de nome, imagem, isolamento e ausência de mounts preexistentes antes de qualquer remoção.

#### Scenario: CLI Docker usa abreviação por padrão
- **WHEN** a operação descobre o alvo que acabou de criar ou deseja limpar
- **THEN** a consulta solicita ID completo e a validação usa os64hex, sem relaxar para prefixos

### Requirement: Timestamp Restic compatível com runtime de recuperação

O parser de snapshots SHALL aceitar timestamps RFC3339Nano emitidos pelo Restic no Python3.10 do host, normalizando frações dos segundos para a precisão de microssegundos do datetime. A conversão SHALL preservar o instante UTC nessa precisão e MUST rejeitar data inválida ou ausência de timezone.

#### Scenario: Snapshot emitido com fração nanosegundo
- **WHEN** o Restic retorna uma fração de1a9dígitos e timezone explícito
- **THEN** o host interpreta o snapshot na mesma precisão de microssegundos da engine moderna, sem recusar uma cópia válida por diferença de runtime
