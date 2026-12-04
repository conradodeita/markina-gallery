# Spec Delta

## ADDED Requirements

### Requirement: Operação B1 usa o canal SSH restrito configurado

Workflows de compatibilidade/publicação SHALL usar o environment production e comprovar sua revisão humana real; revisão do bundle MUST permanecer em global-backup-release. O canal SHALL aceitar somente opcode B1 com SHA completo e launcher/caller pinados, recebendo apenas JSON no stdin. Shell arbitrário do cliente, credenciais em argv e alterações implícitas de segredos MUST ser recusados.

#### Scenario: Configuração de conexão não pertence ao ambiente do job
- **WHEN** o workflow não recebe os cinco parâmetros SSH exigidos
- **THEN** recusa antes de conectar e não gera evidência de compatibilidade

#### Scenario: Cliente envia outro comando ou outro conteúdo executável
- **WHEN** o comando não corresponde ao opcode fechado ou o launcher diverge do blob revisado
- **THEN** o wrapper recusa sem executar o payload do cliente

### Requirement: Nova preparação preserva plano de outra revisão

Preparações com execution_sha SHALL usar diretório composto pelo hash da candidata e SHA, com seu modelo apontando à mesma versão. Planos legados SHALL permanecer imutáveis e só serão aceitos para o SHA que registram.

#### Scenario: Mesmo Nginx candidato e outro SHA aprovado
- **WHEN** uma nova unidade é preparada após correção de transporte
- **THEN** seus arquivos ficam em namespace distinto, sem sobrescrever o plano anterior

### Requirement: Publicação preserva variável ausente nos workers

O preparador B1 SHALL preservar a ausência de LANG no worker e preview-adjustment-worker quando a imagem candidata acrescenta esse default. Compose MUST representar a remoção explicitamente e o executor MUST comprovar o mesmo ambiente efetivo no Engine. Outros defaults novos e qualquer unset em API/web MUST continuar recusados.

#### Scenario: Imagem acrescenta LANG ao worker que não o tinha
- **WHEN** o original não contém LANG e a imagem candidata contém essa chave
- **THEN** o modelo usa unset explícito e o container candidato comprovado permanece sem LANG, preservando as demais variáveis

#### Scenario: Outra variável nova ou unset não autorizado
- **WHEN** uma imagem acrescenta outra chave ou um modelo tenta remover outra variável
- **THEN** a preparação ou prova recusa antes de alterar serviços

### Requirement: Release do backup PostgreSQL é separado do release API/web
A publicação do backup PostgreSQL global SHALL usar fluxo protegido e allowlist próprios, separado do release API/web. O fluxo API/web vigente SHALL continuar a recusar migrations, alterações de Docker/Compose e workers; caminhos genéricos não podem ampliar nenhum dos dois escopos.

#### Scenario: Candidato global de backup
- **WHEN** o candidato inclui as migrations ou o target de worker do backup global
- **THEN** o release API/web o recusa e somente o fluxo protegido específico pode avaliar sua publicação

#### Scenario: Transição conjunta autorizada em 01/12/2026
- **WHEN** o canal B1 prepara a candidata conjunta com hotfixes, carteira finita, bindings/Rclone e backup global
- **THEN** SHALL aceitar somente paths explicitamente revisados na lista B1 e registrar os blobs do SHA final no manifesto
- **AND** SHALL preservar o gate API/web convencional sem ampliação e recusar arquivos extras, CI/SHA/run ou fingerprint divergentes
- **AND** preparação local/CI MUST NOT autorizar provisionamento, migrations operacionais, deploy, conversão da carteira real ou ativação de providers/rotinas

### Requirement: Código e artefatos de release pertencem ao mesmo SHA
O fluxo específico SHALL exigir SHA completo alcançável em `main`, CI verde para esse SHA, diff dentro da allowlist exata e bundles imutáveis vinculados ao mesmo run; inventário e aprovação SHALL ser vinculados ao SHA e fingerprint correspondentes.

#### Scenario: SHA, CI, diff ou bundle diverge
- **WHEN** qualquer evidência, path, bundle ou inventário pertence a outro SHA/run ou excede a allowlist
- **THEN** o fluxo falha fechado antes de alterar o schema ou iniciar serviços

#### Scenario: Manifesto transportado entre jobs
- **WHEN** o criador grava o manifesto e o job seguinte verifica o artifact
- **THEN** o SHA-256 dos bytes canônicos gravados SHALL ser idêntico ao digest verificado, sem newline/BOM acrescentado pelo criador

### Requirement: Migrations do backup são explícitas e ordenadas
O fluxo SHALL aplicar somente a cadeia aprovada `20261127_0127` → `20261128_0128` → `20261128_0129` → `20261130_0130` → `20261130_0131` → `20261130_0132` → `20261201_0133`, com a imagem `migrate` do mesmo SHA, e confirmar a revisão `20261201_0133` antes de iniciar os binários compatíveis de `api`, `web` e `worker`.

#### Scenario: Migração compatível
- **WHEN** o preflight confirma a revisão inicial exata, backup validado e aprovação do inventário, e as sete migrations concluem na ordem
- **THEN** o fluxo verifica a revisão final antes de iniciar somente os serviços incluídos no bundle aprovado

#### Scenario: Revisão inicial, migration ou revisão final diverge
- **WHEN** o schema não corresponde ao ponto de partida, uma migration falha ou a revisão final não é `20261201_0133`
- **THEN** o fluxo interrompe a publicação, preserva dados e evidências e não inicia binários incompatíveis

### Requirement: Rollback de código preserva o schema expandido
Após aplicar a cadeia de migrations, rollback de aplicação SHALL preservar o schema expandido e os registros operacionais. O fluxo MUST NOT executar downgrade enquanto houver registros de operação/auditoria, e MUST NOT tratar restauração do banco ativo como rollback automático.

#### Scenario: Falha após migration
- **WHEN** a publicação de código falha depois que uma ou mais migrations foram aplicadas
- **THEN** o fluxo interrompe novas mutações, conserva o schema/dados e usa somente recuperação de código previamente aprovada e compatível

### Requirement: Publicação não ativa o backup sem seus gates próprios
A publicação SHALL manter a rotina global inativa até configuração de destino/custódia, capacidade e ensaio aprovados separadamente. Restore local sintético autorizado SHALL selecionar somente o snapshot mais recente validado, sem fallback; SHALL limpar imediatamente recursos e recibos temporários, preservando apenas o registro operacional mínimo e sanitizado.

#### Scenario: Gates de ativação ausentes
- **WHEN** destino, custódia, capacidade ou ensaio ainda não foram aprovados
- **THEN** nenhum backup, retenção, prune, upload remoto ou restore operacional é iniciado

#### Scenario: Restore sintético local
- **WHEN** um teste local de recuperação é autorizado e existe snapshot validado
- **THEN** usa somente o mais recente validado, não tenta snapshot anterior e remove recursos/recibos transitórios ao terminar, inclusive após falha

### Requirement: Imagens do bundle comprovam identidade antes do empacotamento
Cada imagem SHALL comprovar Image ID SHA-256, plataforma linux/arm64, revision igual ao SHA aprovado e target correspondente entre migrate, api, web e backup-worker antes de entrar no bundle. Tags não substituem essa prova.

#### Scenario: Imagem de outra revisão ou papel
- **WHEN** imagem, plataforma ou labels divergem, estão ausentes ou são ambíguos
- **THEN** a preparação SHALL falhar antes de salvar o bundle

### Requirement: Importação não substitui a prova de identidade do bundle
Antes de parar escritores ou aplicar schema, o executor SHALL verificar que cada imagem importada corresponde ao Image ID do bundle aprovado, plataforma linux/arm64 e labels do SHA e papel esperados. Um resultado textual de docker load ou tag não constitui essa prova. A verificação SHALL ocorrer sob o lock operacional do executor e usar o recibo verificado do bundle, não IDs livres enviados pelo usuário.

#### Scenario: Imagem importada difere da imagem aprovada
- **WHEN** qualquer um dos quatro targets está ausente, duplicado, tem Image ID diferente ou metadados incompatíveis
- **THEN** a verificação SHALL recusar a sequência antes de parar escritores, aplicar migrations ou publicar serviços, sem remover imagens para compensar

### Requirement: Conferência de modelos e drenagem dos escritores B1
O executor SHALL conferir identidades e configuração efetiva dos seis escritores api, worker, preview-adjustment-worker, face-search-worker, face-index-worker e face-maintenance-worker. A prova semântica SHALL reutilizar o contrato de comparação Docker/Compose sem ampliar a allowlist mutável API/web. Dados sensíveis de configuração MUST permanecer em memória no host; somente identidade, digest e códigos de categoria podem sair.

#### Scenario: Configuração divergente
- **WHEN** ambiente, mounts, rede, política de restart, comando ou outro campo protegido diverge do modelo aprovado
- **THEN** a prova SHALL recusar o plano sem expor valores nem corrigir o runtime automaticamente

#### Scenario: Parada do worker de ajuste
- **WHEN** preview-adjustment-worker recebe SIGTERM ou SIGINT
- **THEN** SHALL concluir o process_one em curso antes de sair, não iniciar outro ciclo e interromper a espera ociosa sem alterar filas, créditos ou retries

#### Scenario: Escritores ou sessão de banco ainda ativos
- **WHEN** não existe prova de saída graciosa dos seis escritores e de ausência de sessões/transações de escrita incompatíveis com a migration
- **THEN** o executor MUST NOT aplicar schema nem escalar automaticamente para kill, limpar leases ou declarar quiescência pela ausência de mensagens de erro

#### Scenario: Upstream estático indisponível durante a drenagem aprovada
- **WHEN** a candidata Nginx já foi validada sintaticamente e entrou em `maintenance_verified`, e um writer atendido por upstream estático para durante a drenagem
- **THEN** a revalidação SHALL manter binding, modelo, bytes/hashes e HTTP503 local/público, sem repetir `nginx -t` contra o upstream já parado
- **AND** a validação sintática SHALL continuar obrigatória antes do primeiro sinal e nos demais caminhos de aplicação/reversão

### Requirement: Preparação B1 de modelos privados é pura e vinculada ao runtime
O preparador local SHALL traduzir somente um writer explicitamente identificado por papel/projeto/IDs/fingerprint de configuração, saudável e em execução, preservando a configuração efetiva suportada. O resultado MUST permanecer review_required até resolução Compose, revalidação e autorização operacional próprias. A tradução MUST NOT ampliar as allowlists mutáveis ou as entradas públicas da adoção API/web.

#### Scenario: Preparar worker com configuração histórica divergente
- **WHEN** o chamador fornece inspect de worker e imagem com identidades e fingerprint esperados
- **THEN** o modelo privado SHALL preservar TOTP, versão, labels, hostname, cgroup, mounts/redes e políticas traduzíveis do runtime, passar na prova semântica pura e fornecer somente um resumo sanitizado por padrão, sem executar I/O ou instalar modelos

#### Scenario: Identidade, saúde ou configuração divergente
- **WHEN** papel/projeto/ID/imagem/fingerprint diverge, o serviço não está saudável/em execução ou há campo não suportado
- **THEN** o preparador SHALL recusar a proposta sem expor configuração privada, retornar sucesso parcial ou alterar os dados de entrada

### Requirement: Resolução Compose B1 preserva o runtime preparado
O validador SHALL vincular o modelo preparado ao runtime revalidado e exigir resolução independente com exatamente o serviço/projeto/imagem esperados e prova semântica completa. Valores privados literais MUST sobreviver à resolução sem interpolação. Resolução verificada MUST NOT significar instalação, aprovação operacional ou quiescência.

#### Scenario: Roundtrip de configuração privada
- **WHEN** a proposta vinculada ao runtime é resolvida por Compose
- **THEN** o resultado SHALL preservar ambiente, comandos, labels, redes, volumes e políticas, manter review_required e instalação não realizada e emitir somente resumo sanitizado por padrão

#### Scenario: Deriva ou resolução incompatível
- **WHEN** configuração/saúde/identidade diverge da proposta, resolução falha ou inclui serviço/imagem/campo não autorizado
- **THEN** o validador SHALL recusar com erro sanitizado e não instalar ou alterar o modelo/runtime

#### Scenario: Limite de memória e swap existente
- **WHEN** o runtime possui limite total MemorySwap suportado
- **THEN** a tradução SHALL preservar esse valor em memswap_limit e a prova SHALL recusar divergência, quantidade inválida ou limite total positivo menor que a memória, sem alterar o host ou ignorar o campo

### Requirement: Instalação imutável dos modelos privados B1

O instalador SHALL publicar os quatro modelos de consumidores B1 na raiz fixa, atomicamente e sem sobrescrita, exigindo SHA, bindings e resolução revalidados sob lock. Diretórios SHALL ser root:root0700 e arquivos regulares root:root0600 sem links. Dados privados MUST permanecer no host, com recibo sanitizado. A instalação MUST NOT alterar runtime, ponte API/web, Env ou serviços.

#### Scenario: Publicação de modelos comprovados
- **WHEN** os quatro modelos resolvidos correspondem aos bindings aprovados e o runtime permanece estável
- **THEN** o instalador grava staging privado e publica atomicamente o conjunto imutável por SHA/runtime digest, sem conteúdo privado no recibo

#### Scenario: Drift, links ou destino existente
- **WHEN** identidade/saúde/configuração diverge, há metadata insegura ou o destino existe
- **THEN** o instalador recusa sem sobrescrever arquivos ou alterar serviços, preservando qualquer staging para diagnóstico protegido

### Requirement: Parada B1 sem força e com prova de sessões

O coordenador SHALL conferir modelos, handlers e bindings dos seis escritores antes de SIGTERM, parar API antes dos consumidores e exigir saídas normais sem OOM/restart. Timeout ou drift MUST bloquear migration sem kill/restart automático. Após saída, SHALL exigir zero outras sessões cliente e revalidar escritores parados. Recibos MUST ser sanitizados e não constituem autorização operacional.

#### Scenario: Handler ausente antes da primeira parada
- **WHEN** qualquer escritor não comprova saída graciosa
- **THEN** nenhum sinal é enviado e a coordenação recusa, preservando o runtime

#### Scenario: Trabalho em curso ultrapassa prazo
- **WHEN** um escritor continua ativo após o deadline monotônico da fase
- **THEN** o coordenador registra os papéis já sinalizados e falha sem kill, limpeza de filas ou auto-restart

#### Scenario: Sessão cliente remanescente
- **WHEN** os seis escritores saíram mas existe outra sessão cliente ou não é possível conferir sessões
- **THEN** a quiescência é recusada e nenhuma sessão é terminada automaticamente

### Requirement: Pré-condição da transição do ajuste legado

A transição inicial SHALL exigir manutenção confirmada, os cinco demais writers parados, binding exato do ajuste e contagens inteiras zero de fila queued/processing e transações. Dados ausentes, bool ou divergência MUST recusar elegibilidade. Validação pura MUST NOT enviar sinais ou autorizar operação remota.

#### Scenario: Evidência de ociosidade incompleta
- **WHEN** qualquer pré-condição está ausente ou há fila/transação remanescente
- **THEN** a transição é recusada sem interromper o ajuste ou modificar jobs

### Requirement: Transição inicial restrita do ajuste legado

A transição SHALL aceitar somente a imagem legada comprovada e bindings completos, manutenção e cinco produtores parados. Fila e transações SHALL estar vazias em nova observação antes do único SIGINT. A saída MUST ser130 sem OOM/restart/drift; timeout ou falha SHALL recusar sem força, retry de sinal, restart ou alteração de jobs. A função local MUST NOT autorizar migration ou operar remotamente.

#### Scenario: Trabalho surge durante a checagem final
- **WHEN** fila ou transação reaparece antes do sinal
- **THEN** o fluxo volta à espera limitada sem enviar sinal

#### Scenario: Sinal enviado e retorno incerto
- **WHEN** ocorre timeout ou erro após tentativa de SIGINT
- **THEN** o recibo registra a tentativa, recusa conclusão e não repete o sinal ou reinicia o worker

### Requirement: Observação protegida dos escritores e do PostgreSQL B1

O adapter SHALL usar Docker local fixo, IDs/projetos/imagens aprovados e recusar inventário incompleto ou writer adicional. SQL SHALL ser fixo, somente leitura, limitado no tempo e retornar apenas contagens com visibilidade comprovada de todas as sessões cliente. Erros MUST ser sanitizados; a observação MUST NOT sinalizar processos ou modificar banco/serviços.

#### Scenario: Sessão ociosa remanescente
- **WHEN** outro client backend está conectado ao banco alvo, mesmo idle
- **THEN** a contagem o inclui e não informa zero sessões por ausência de transação ativa

#### Scenario: Visibilidade insuficiente
- **WHEN** o usuário não possui superuser ou pg_read_all_stats
- **THEN** o adapter recusa a prova em vez de interpretar sessões ocultas como ausentes

### Requirement: Candidata privada de manutenção preserva configuração Nginx

O preparador SHALL exigir hashes dos arquivos aprovados e substituir somente o include de servidor por candidato guardado HTTP503, preservando o restante. Conteúdo MUST permanecer privado em memória. Preparação MUST NOT aplicar configuração ou declarar manutenção ativa.

#### Scenario: Nginx atual usa binds somente leitura
- **WHEN** a candidata é preparada a partir dos arquivos comprovados
- **THEN** nenhum arquivo do host/container é alterado e aplicação permanece gate separado

### Requirement: Modelo de manutenção Nginx preserva runtime aprovado

O preparador B1 SHALL comprovar o modelo privado contra o runtime aprovado e alterar somente a origem do bind nginx.conf para caminho derivado do hash da candidata. Imagem, ambiente, políticas, redes, porta127.0.0.1:8080 e outros binds MUST permanecer iguais. Preparação MUST NOT instalar arquivos, recriar serviços ou declarar manutenção ativa. A guarda API/web MUST permanecer inalterada.

#### Scenario: Modelo tenta mudar outro atributo
- **WHEN** a resolução candidata muda imagem, ambiente, porta, rede ou outro bind
- **THEN** o preparador recusa sem retornar um par aprovado

#### Scenario: Proxy muda durante a preparação
- **WHEN** o binding integral observado diverge antes ou depois da resolução
- **THEN** o preparador recusa e não instala nem aplica o modelo

#### Scenario: Par preparado para revisão
- **WHEN** modelos, hashes, identidade e diferença exclusiva são comprovados
- **THEN** o resultado mantém conteúdo privado e informa somente hashes e estado não aplicado

### Requirement: Sequência inicial B1 conserva a exceção legada restrita

O coordenador inicial SHALL drenar API e quatro consumidores compatíveis antes de usar a transição legada existente. Manutenção, modelos e identidades dos seis MUST ser comprovados e revalidados. Somente após saída0 dos cinco e saída130 do ajuste legado SHALL exigir zero sessões cliente. O contrato normal dos seis MUST permanecer estrito; recibos MUST NOT autorizar migration ou executar recuperação automática.

#### Scenario: Ajuste ainda está processando
- **WHEN** os cinco produtores pararam e a fila ou uma transação permanece ativa
- **THEN** a transição legada aguarda dentro do prazo existente, sem enviar SIGINT antecipadamente

#### Scenario: Sessão residual após todas as saídas
- **WHEN** os seis pararam mas outra sessão cliente permanece ou não pode ser contada
- **THEN** a quiescência é recusada, preservando recibo das tentativas e sem migration

#### Scenario: Manutenção ou identidade deixa de ser comprovada
- **WHEN** a evidência muda em qualquer fase
- **THEN** o coordenador interrompe novos sinais sem reiniciar processos ou enfraquecer o contrato normal

### Requirement: Executor de manutenção conserva plano e tentativas

O executor B1 SHALL instalar plano/modelos privados imutáveis e adquirir o lock comum real antes de operar. SHA/fingerprint e hashes MUST ser exatos. Cada comando mutável SHALL ter tentativa persistida antes da chamada. Estado incerto MUST recusar repetição automática, sem força ou alteração de provenance.

#### Scenario: Processo interrompido após tentativa
- **WHEN** o journal registra parada ou recriação tentada sem conclusão verificada
- **THEN** nova aplicação ou reversão é recusada e os artefatos são preservados para diagnóstico

### Requirement: Manutenção aplica e reverte somente o proxy comprovado

O executor SHALL comprovar configuração, redes, fontes e peers antes/depois da troca exclusiva do Nginx Markina. Parada MUST ser graciosa sem fallback forçado. Sucesso SHALL exigir saúde e HTTP local/público coerentes; reversão SHALL usar o modelo original e exigir tráfego saudável. A biblioteca MUST NOT autorizar migration ou operação remota por si só.

#### Scenario: Candidata saudável mas sem barreira pública
- **WHEN** o Nginx responde saudável porém uma rota de aplicação não retorna503 no destino aprovado
- **THEN** o executor não registra manutenção verificada nem prossegue para migration

#### Scenario: Peer ou origem muda
- **WHEN** um serviço vizinho, rede ou arquivo aprovado diverge durante a operação
- **THEN** o executor recusa conclusão sem reparar, reiniciar ou sobrescrever recursos

#### Scenario: Sintaxe usa upstream com nome interno
- **WHEN** a candidata aprovada contém nomes literais de backends a resolver durante nginx-t
- **THEN** o teste isolado SHALL mapeá-los somente para loopback, com rede desabilitada, sem alterar bytes/DNS reais ou alegar conectividade dos backends

### Requirement: Adapter B1 persiste sinais sob manutenção e lock

O adapter SHALL vincular planos/handlers/modelos/maintenance a fingerprint aprovado, adquirir o lock comum e reutilizar os coordenadores existentes. Cada sinal explícito SHALL ter tentativa durável anterior. Manutenção503 e observações de lifecycle MUST permanecer comprovadas; nova execução com journal existente MUST ser recusada. Sucesso MUST NOT autorizar migration/publicação.

#### Scenario: Fonte de modelo muda antes da drenagem
- **WHEN** um dos seis modelos privados não corresponde ao hash/plano aprovado
- **THEN** o adapter recusa antes de sinalizar qualquer writer

#### Scenario: Writer parado libera IP dinâmico
- **WHEN** somente campos dinâmicos conhecidos mudam nos mesmos seis containers comprovados
- **THEN** a drenagem continua pela prova de lifecycle sem ignorar alteração de configuração ou dos demais peers

#### Scenario: Tentativa de sinal já registrada
- **WHEN** uma execução anterior deixou journal de drenagem para o fingerprint
- **THEN** o adapter preserva o estado e recusa nova execução sem reenviar sinais

### Requirement: Modelos de publicação B1 fixam configuração e imagens

O preparador SHALL comprovar bundle/imagens e bindings dos quatro serviços permitidos antes de clonar modelos. Somente imagem, versão e metadata gerenciada SHALL mudar. Comandos, defaults, políticas e configuração privada MUST ser preservados; novos defaults de ambiente/porta/volume MUST ser recusados. O resultado MUST permanecer candidato privado sem instalar/publicar serviços ou autorizar migration.

#### Scenario: Imagem importada não pertence ao bundle
- **WHEN** o ID, target ou revisão de uma imagem diverge do recibo verificado
- **THEN** nenhum modelo candidato é retornado

#### Scenario: Nova imagem introduz default não explicado
- **WHEN** há variável, porta exposta ou volume não presentes no runtime aprovado
- **THEN** a preparação recusa até revisão explícita desse delta

### Requirement: Publicação B1 preserva recuperação e sequência protegida

O programa SHALL vincular bundle/modelos/manutenção/drenagem e compatibilidade ao fingerprint aprovado, com tentativas duráveis e lock comum. Backup recuperável MUST preceder a cadeia migrate existente. Containers/modelos anteriores MUST ser preservados; falha MUST interromper sem downgrade, restore ativo ou repetição automática. Novos serviços e reabertura MUST exigir identidade, saúde e inventário final reconciliados.

#### Scenario: Migration retorna estado incerto
- **WHEN** a cadeia não termina com revisão0133 comprovada
- **THEN** novos serviços não são iniciados e schema/artefatos são preservados para diagnóstico

#### Scenario: Serviço candidato falha após retenção do original
- **WHEN** a publicação não consegue provar saúde/configuração do novo ID
- **THEN** o original permanece retido e parado, sem restart ou rollback automático

#### Scenario: Inventário de reabertura contém container adicional
- **WHEN** um peer não pertence aos originais preservados ou aos novos IDs do journal
- **THEN** o tráfego continua em manutenção e a liberação é recusada

#### Scenario: API candidata ainda não está saudável durante a publicação
- **WHEN** o journal autenticado da publicação ainda não comprova a API candidata saudável
- **THEN** a barreira SHALL verificar binding, modelo, bytes, saúde do Nginx e HTTP503 sem repetir `nginx -t` enquanto o upstream está indisponível
- **AND** após a API candidata saudável ser comprovada, a barreira MUST voltar a executar `nginx -t` e exigir sucesso antes de prosseguir

### Requirement: Caller B1 reconstitui somente o programa privado comprovado

O staging SHALL preservar o contexto de drenagem vinculado ao fingerprint existente. O loader SHALL aceitar somente SHA/digests e revalidar metadata privada, programa/manutenção/drenagem e bundle real pelo verificador existente antes de retornar objetos. Caminho livre, recibo JSON como prova do bundle e substituição de contexto ausente MUST ser recusados. Carregar o programa MUST NOT executar ou autorizar automaticamente a janela.

#### Scenario: Contexto privado diverge do programa
- **WHEN** o contexto de drenagem ou o pacote em cache não corresponde aos digests aprovados
- **THEN** o loader recusa sem comandos mutáveis nem sobrescrita do journal

#### Scenario: Nova invocação usa programa já iniciado
- **WHEN** o journal de manutenção ou publicação não está preparado
- **THEN** o loader recusa e preserva a evidência da tentativa anterior

### Requirement: Canal B1 autentica execução e importa somente fonte pinada

O caller SHALL importar somente módulos enumerados do SHA main aprovado e conferir CI/dispatch/environment/reviewer reais. O run-name MUST vincular os seletores e rerun MUST ser recusado. Token SHALL transitar somente pelo stdin privado. Evidência sem execução dedicada comprovada MUST ser recusada antes da manutenção. Canais API/web e inventário MUST permanecer inalterados.

#### Scenario: Aprovação remota pertence a outro programa
- **WHEN** o título da execução ou environment/reviewer não corresponde aos seletores aprovados
- **THEN** o caller recusa sem iniciar manutenção, signals ou migrations

#### Scenario: Compatibilidade não tem execução dedicada comprovada
- **WHEN** o recibo não aponta a um job dedicado concluído no sourceSHA informado
- **THEN** a publicação recusa antes da manutenção, preservando o programa preparado

### Requirement: Schema novo preserva consultas dos faciais antigos

A prova SHALL aplicar baseline0126 e a cadeia0133 num PostgreSQL sintético isolado e consultar o schema pelas três imagens faciais originais. SELECT LIMIT0 dos modelos antigos e claim_next vazio por classe MUST passar. Probes MUST NOT usar entrypoints de worker, fotos, Redis ou configuração do DB ativo. Sucesso SHALL exigir limpeza comprovada dos recursos próprios e peers intactos.

#### Scenario: Campo antigo ou consulta de seleção incompatível
- **WHEN** uma imagem antiga não consegue consultar seus modelos ou selecionar trabalho vazio no schema0133
- **THEN** o gate é recusado sem publicar serviços nem migrar o banco ativo

#### Scenario: Cleanup próprio não pode ser comprovado
- **WHEN** um ID próprio continua ativo ou não corresponde às labels esperadas
- **THEN** o recibo não indica validação e nenhum recurso preexistente é alterado

### Requirement: Exit SSH zero não substitui recibo verificado

O workflow SHALL chamar explicitamente o wrapper B1 e verificar recibo único do tipo esperado, vinculado aos seletores/proveniência e ao resultado completo. Recibo ausente, duplicado ou divergente MUST recusar mesmo com exit0.

#### Scenario: Shell apenas atribui variável
- **WHEN** SSH retorna0 sem executar o caller e sem emitir recibo
- **THEN** o job falha e nenhuma compatibilidade é declarada validada

### Requirement: Inventário explícito de peers históricos parados na drenagem
O observador B1 SHALL excluir da seleção operacional somente peers históricos de writers individualmente inventariados, parados e intactos, vinculados ao fingerprint da drenagem e aos peers exatos da manutenção. O loader MUST reconstruir esse inventário privado sem alterar contextos legados. Nenhum histórico SHALL receber comando mutável para passar a guarda.

#### Scenario: Histórico aprovado é preservado sem disputar a seleção operacional
- **WHEN** uma API antiga parada está inventariada por ID e snapshot exatos nos peers da manutenção e no contexto da drenagem
- **THEN** o observador SHALL selecionar a API operacional aprovada e conferir presença, binding integral, nome, restart count e estado Docker exatos do histórico em cada observação, sem comandos mutáveis

#### Scenario: Duplicata não aprovada ou histórico alterado bloqueia a drenagem
- **WHEN** existe duplicata não inventariada, histórico ausente, retomado ou com identidade, configuração, nome, restart count ou estado alterados
- **THEN** o observador SHALL recusar antes de qualquer sinal, backup ou migration

#### Scenario: Histórico não está vinculado à manutenção
- **WHEN** o inventário histórico não corresponde aos peers exatos do plano de manutenção ou tenta incluir um ID operacional, DB ou recurso de terceiro
- **THEN** a preparação SHALL recusar sem produzir autorização operacional

### Requirement: Probe de sintaxe lê configurações privadas sem alterar permissões
O validador isolado Nginx B1 SHALL conseguir ler os arquivos privados montados somente leitura por DAC_READ_SEARCH, mantendo CHOWN já necessário, rootfs somente leitura, rede none e limites. O executor MUST preservar UID, modo e bytes dos arquivos originais e não conceder bypass de escrita ou privilégios ao serviço ativo.

#### Scenario: Configuração pertence ao usuário operacional com modo0600
- **WHEN** o probe valida uma configuração privada legível pelo runtime original
- **THEN** SHALL ler o arquivo sem chmod/chown, mantendo mountsreadonly e recusando sintaxe inválida antes de qualquer parada do proxy

### Requirement: Ordem de MaskedPaths não altera a proteção comprovada
A projeção Nginx B1 SHALL comparar MaskedPaths por valores únicos em ordem canônica, mantendo a prova semântica do conjunto fechado de proteções e a comparação exata dos demais campos. MUST recusar lista inválida, duplicatas ou alteração do conjunto. Hashes brutos do inventário e planos históricos SHALL permanecer intactos.

#### Scenario: Docker reordena os mesmos caminhos ao recriar
- **WHEN** a recriação preserva todos os caminhos protegidos e somente muda sua ordem
- **THEN** a projeção SHALL ser equivalente sem alterar runtime ou histórico

#### Scenario: Caminho é removido, acrescentado ou duplicado
- **WHEN** MaskedPaths deixa de corresponder aos valores únicos comprovados
- **THEN** a validação SHALL recusar sem liberar publicação ou reabertura

### Requirement: Pré-validação protegida não autoriza efeitos de publicação
O canal B1 SHALL oferecer preflight_only explícito e padrão verdadeiro, com identidade/revisão reais e recibo distinto vinculado ao SHA/programa/run. A pré-validação MUST compartilhar os checks de evidências e estado da publicação, sem comandos mutáveis ou escrita de estado. Publicação mutável SHALL passar pela mesma pré-validação antes de operar; seus guards continuam exigindo aprovação própria.

#### Scenario: Operador aprova somente a pré-validação
- **WHEN** o workflow autenticado pede preflight_only verdadeiro
- **THEN** o caller SHALL conceder somente leituras sob lock e retornar preflight_verified sem iniciar manutenção, backup, sinais ou migration
- **AND** essa aprovação e recibo MUST ser recusados como autorização ou prova de publicação concluída

#### Scenario: Pré-validação falha
- **WHEN** algum gate de evidência, identidade, modelo ou estado recusa
- **THEN** o workflow SHALL falhar antes de efeitos e o caller MUST registrar somente tipo/status e frames internos sanitizados, sem mensagens/locals/token/headers

### Requirement: Repetição limitada somente para leitura transitória GitHubAPI
O caller B1 SHALL repetir somente leituras autenticadas idênticas que falhem por HTTP502/503/504 ou conexão/timeout transitórios, no máximo três tentativas com pausas limitadas. MUST continuar recusando autorização, evidência inválida, redirecionamento, TLS inválido e esgotamento. Comandos operacionais e mutações SHALL jamais receber repetição automática por esse mecanismo.

#### Scenario: Leitura de CI recebe502 antes de efeitos
- **WHEN** a API falha transitoriamente e uma tentativa posterior retorna evidência válida
- **THEN** o caller SHALL validar integralmente essa evidência antes de avançar, sem repetir nenhuma operação de servidor

#### Scenario: Gate recusa ou leitura permanece indisponível
- **WHEN** há401/403/404/429, falha de integridade/política ou três leituras transitórias falham
- **THEN** o caller MUST falhar fechado com diagnóstico sanitizado e não iniciar publicação

### Requirement: Continuidade B1 exige expansão anterior comprovada e nova autorização

A continuidade do B1 após expansão SHALL exigir um programa novo, vinculado ao run anterior autenticado e aos journals privados originais. A prova MUST identificar o mesmo banco, o backup validado, o schema final `20261201_0133` e a recusa anterior sem tentativa de publicação de serviços. A manutenção anterior restaurada e a saúde dos serviços originais MUST ser verificadas. O caminho inicial SHALL continuar exigindo `20261113_0126`.

#### Scenario: Evidência anterior ou estado atual diverge
- **WHEN** o run, a revisão, os journals, o banco, o backup ou o inventário não correspondem aos vínculos aprovados, ou houve tentativa anterior de publicar serviços
- **THEN** o executor SHALL recusar a continuidade antes de manutenção ou sinais e preservar as evidências existentes

#### Scenario: Continuidade aprovada com schema final comprovado
- **WHEN** um novo programa obtém aprovação própria, o preflight é comprovado e o schema `0133` é confirmado antes e depois da drenagem sem sessões residuais
- **THEN** o executor SHALL publicar e reabrir pela sequência protegida, registrando a origem da expansão e a saúde final
- **AND** o programa MUST NOT autorizar backup, migration, downgrade ou restauração do banco ativo

### Requirement: Drenagem reconhece saída normal concorrente com leitura do handler

A observação SHALL exigir identidade, lifecycle, handler previstos antes de cada sinal. Quando a leitura do handler falhar após SIGTERM documentado para aquele writer, uma nova leitura autenticada MUST comprovar saída zero, sem mudança de identidade, lifecycle, reinício ou OOM antes de tratar o writer como encerrado. Divergência de hash ou leitura falha de writer ativo ou sem SIGTERM documentado MUST recusar a drenagem. O diagnóstico SHALL permanecer sanitizado.

#### Scenario: O writer termina depois da inspeção e antes da leitura
- **WHEN** o writer tem SIGTERM registrado, o probe falha e a releitura comprova saída zero do mesmo container com lifecycle preservado
- **THEN** a observação SHALL registrar o processo encerrado e a drenagem pode seguir pelas guardas existentes

#### Scenario: O proxy original é recriado para recuperar tráfego
- **WHEN** o journal anterior comprova a reversão e um novo inventário autenticado encontra outro ID de Nginx para a mesma imagem, arquivos, redes, projeção e modelo original resolvido
- **THEN** a prova histórica SHALL continuar válida, com o binding atual do proxy conferido pelo programa novo
- **AND** se qualquer configuração protegida divergir, o preflight MUST recusar


### Requirement: Inspeção preserva unset explícito do worker
O executor SHALL aceitar a representação bare LANG do Engine somente quando o modelo autorizado remove LANG num worker originalmente sem essa variável. SHALL preservar o snapshot bruto e recusar duplicatas, outros unsets e valores inesperados.

#### Scenario: Engine retorna marcador de remoção
- **WHEN** Config.Env contém LANG sem valor e o modelo autorizado exige sua remoção
- **THEN** as provas semânticas SHALL considerar LANG ausente sem alterar o binding bruto

### Requirement: Candidato nunca iniciado permanece preservado
O observador SHALL aceitar candidato B1 created somente no inventário privado explícito e autenticado, com nome de falha, revisão identificada, zero reinícios/PID/exit e timestamps nunca iniciados. MUST recusar candidatos desconhecidos ou qualquer alteração do snapshot.

#### Scenario: Worker criado e preservado após falha
- **WHEN** o operador inventaria individualmente o candidato nunca iniciado
- **THEN** o observador SHALL conferir seu snapshot sem selecioná-lo como writer e sem iniciar ou remover o container

### Requirement: Imagem API mantém compatibilidade HTTP das dependências
A imagem candidata SHALL usar combinação explicitamente validada de FastAPI/OpenTelemetry e responder HTTP200 ao healthcheck antes da publicação.

#### Scenario: Resolução transitiva altera assinatura de logging
- **WHEN** uma dependência incompatível causa erro no middleware HTTP
- **THEN** o gate SHALL recusar a imagem e a resolução SHALL ser corrigida antes de nova janela

### Requirement: Continuidade reconhece somente pins HTTP revisados
A continuidade em schema expandido SHALL preservar vínculo histórico de backup/restore e identidade dos blobs das ferramentas. Somente o delta exato FastAPI0.165.1/OpenTelemetryAPI1.44.0 aprovado pode diferir em requirements; demais bytes SHALL permanecer idênticos. O caminho inicial MUST manter igualdade estrita.

#### Scenario: Delta não afeta ferramentas de backup
- **WHEN** apenas os pins HTTP explícitos diferem, os outros blobs são idênticos e provas/revisões históricas permanecem válidas
- **THEN** o caller SHALL conservar essa proveniência sem iniciar backup/migration novos

#### Scenario: Dependência ou ferramenta adicional muda
- **WHEN** há qualquer diferença fora do delta autorizado
- **THEN** a prova histórica MUST ser recusada

#### Scenario: Restore histórico depende da expansão autenticada
- **WHEN** a publicação continua com schema expandido e o restore histórico tem somente o delta HTTP aprovado
- **THEN** o executor SHALL autenticar a expansão para o mesmo SHA antes do restore, sem efeitos enquanto qualquer prova estiver pendente ou recusada
