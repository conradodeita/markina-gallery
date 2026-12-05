# Plano operacional revisável — sem execução autorizada neste documento

## NO-GO atual

A candidata permanece em branch/PR draft. Em 05/12, o proprietário solicitou continuar com o deploy após a revisão da prévia e conferência cliente: o aceite de avanço da UI está registrado na task 4.2. A CI #1691 de 3dcf607a validou smoke 0134/lint py310 e builds nativos, mas revelou uma regressão no orçamento de consultas de Vendas e pagamentos. A correção local dessa leitura passou em 25 testes e exige CI do próximo SHA. Nenhuma prova operacional é substituída por esse pedido. Não despachar workflows operacionais, instalar suporte, importar imagens, parar serviços ou aplicar migration antes dos gates técnicos e da apresentação do inventário/impacto/fingerprint da operação concreta. A task 2.2 também conserva a lacuna de recuperação após uma troca parcial de serviço; estado incerto é preservado, não reexecutado cegamente.

## Inventário obrigatório antes de qualquer mutação

Confirmar main revisada e CI do SHA exato; ambiente/revisor do bundle e produção; schema ativo 0133; recibo B1 published_verified/run 47443911200 e seletor completo candidate/program a partir dos arquivos protegidos existentes. Conferir todos os IDs, digests, saúde, mounts, redes, bindings, configuração por fingerprint, escritores, filas, transações e capacidade do host compartilhado. IDs e fingerprints antigos são referências de proveniência, nunca inventário atual.

Origem pública prevista: `https://markina.pickyourpic.com.br`; listener local histórico `127.0.0.1:8080`. Nenhum novo domínio, porta, DNS, certificado ou recurso de terceiros. Reconfirmar esses valores no inventário. Aplicação delimitada a api, web, worker e preview-adjustment-worker; três workers faciais retidos, db, redis e proxy devem ter suas invariantes explicitamente reconciliadas. A contagem de serviços do recibo anterior não substitui o inventário nominal.

## Preparação proposta do suporte

1. Construir o bundle pelo workflow manual `post-b1-ui-bundle.yml` em main/attempt 1, verificando manifesto próprio/base dc3806c2 e quatro targets ARM64 por digest. Capacidade deve ser vinculada ao SHA/fingerprint atual. Sua revisão usa o ambiente `global-backup-release`; não publica aplicação.
2. Após autorização operacional específica, preservar a cópia instalada de `/usr/local/sbin/markina-gallery-preflight-ssh-wrapper` e conferir seus bytes/ownership/modo. Instalar somente a nova cópia root-owned revisada, incluindo pins Git exatos de `launch_post_b1_ui.sh` e `post_b1_ui_caller.py`. Manter os pins/seletores B1 e de inventário existentes. Não alterar authorized_keys, sudoers ou credenciais por inferência; divergência exige reconciliação e autorização separadas.
3. Reutilizar a raiz protegida existente `/var/lib/markina-gallery/b1-maintenance`, sem editar os recibos B1. Novos arquivos privados e imutáveis usam ancestrais 0700/arquivos 0600, cache `bundles/<digest>.bundle`, contexto `post-b1-compatibility/<digest>.json` e diretório próprio `<candidate>-<sha>/post-b1-ui-<program>`. Nunca fornecer caminhos arbitrários pelo dispatch. Conferir symlinks, ownership, conteúdo e hashes antes de instalar; não sobrescrever históricos.
4. Preparar em memória MaintenanceExecutor/HostDrain/modelos existentes e `prepare_post_b1_program`, com origem B1, configuração, fontes, recibos e digests atuais. Instalação dos contextos, importação das quatro imagens e `stage` são escritas remotas e só ocorrem no escopo autorizado. Fingerprint ou recibo de preparação não autoriza janela.
5. Obter prova dedicada de compatibilidade 0134 nas **três imagens faciais efetivamente retidas**, via `post-b1-ui-compatibility.yml`, após revisão `production`. PostgreSQL e probes próprios: network none/rede de container exclusivo, sem portas, sem volumes reais, sem copiar ambiente/contas reais; limites existentes do isolador (512 MiB e 0,5 CPU por container, DB mais um probe por vez). Exigir provas por imagem, schema 0134, claim vazio e cleanup verificado.
6. Preparar o restore global isolado compatível 0133 pelo caminho existente com recibo fechado e autenticação do job protegido; não transformar o run histórico 0126 em recibo 0133. A origem/snapshot elegível e a eventual leitura de dados reais exigem autorização própria. Sem esse recibo não instalar um programa elegível para publicação.

## Janela proposta, condicionada à autorização

Apresentar SHA/digests, planos/fingerprints, inventário nominal, capacidade, duração e impacto antes de pedir GO. A janela ativa manutenção 503 e pausa controlada dos escritores aprovados, preserva filas e originais, confirma quiescência, produz backup compatível e aplica exclusivamente 0134 antes de iniciar os candidatos. Usa o lock comum `global-postgresql-publication`; nenhum scheduler, destino ou dispatch é ativado. Troca só os quatro serviços de aplicação; retoma faciais preservados e reabre após saúde/inventário reconciliados.

`post-b1-ui-publication.yml` inicia com `preflight_only=true`. Preflight usa leituras e não pode autorizar apply/quiesce/publicação. Somente aprovação separada do programa/fingerprint e `preflight_only=false` permite o caminho mutável. Tokens passam por JSON 0600 em stdin e nunca são emitidos no recibo.

## Falhas e encerramento

Antes de 0134, falha preserva schema, IDs e evidências; retomar runtime exige inventário e caminho de recuperação explicitamente aprovados. Após 0134, não executar downgrade/stamp nem restore do banco ativo. Retomada automática disponível somente para a mesma operação em `schema_expanded` sem troca iniciada; revalida pausa, schema, backup, digests e fronteiras. Falha parcial de serviço/estado incerto é NO-GO para retry. Preparar e validar a recuperação específica antes de autorizar a janela; não alegar rollback completo por preservar as imagens antigas.

Após execução autorizada: conferir schema, todos os serviços e bindings, HTTP local/HTTPS e telas em sessão autenticada; distinguir recibo técnico `published_verified` do aceite funcional humano. Confirmar configuração/flags, mídia, ledger, volumes e recursos de terceiros preservados. Registrar recibo próprio ou falha com evidências. Conversão/abertura histórica da carteira, task 3.7c e prova fria completa não fazem parte desse encerramento.
