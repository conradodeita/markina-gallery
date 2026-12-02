# Design

## Context

Consulte `proposal.md` para a motivação. Este design não autoriza checkpoint operacional, comando remoto ou chamada externa.

- O candidato local parte de `origin/main` `ad2e7ec171657862b6293be5260c912c47a5c815` e contém 199 paths no diff até o código integrado `2a48edd61dae0a02ee8450fdf0d3780c666ff602`; o commit `d5d33811` registra a integração documental posterior.
- `add-production-app-release-workflow/runtime-gates.json` descreve `api_web_only`, revisão `20261113_0126` e hashes fixos. Seu delta recusa migrations, Docker/Compose, workers e paths desconhecidos. `check_prod_app_release_scope.py` usa paths explícitos, sem allowlist de diretórios de aplicação.
- A especificação principal de `deployment-operations` exige paridade de revisão e interrupção conferida dos escritores antes de migration remota. O fluxo API/web posterior é mais restrito: recria somente API/web e conserva o schema.
- #443 adiciona as migrations lineares 0127 → 0128 → 0129, serviços de backup global, `backend/Dockerfile` com target `backup-worker`, seleção desse target para `worker` no Compose, build/smoke do target na CI e inventário protegido de capacidade no bridge. Esse bridge apenas coleta inventário de leitura; não publica aplicação, não migra banco e não recria serviços.
- A proposta global ainda registra tasks 4.3–4.5 e 5.2 abertas. O proprietário aprovou apenas o contrato de restore isolado para desenvolvimento/testes locais: snapshot mais recente validado sem fallback, remoção imediata de recursos/recibos temporários e persistência somente de registro operacional mínimo sanitizado. A implementação local está com A; este change não a duplica. Não há autorização de host, deploy, migration operacional ou Drive real.

## Goals / Non-Goals

**Goals:**

- Definir um release de backup global que use um canal protegido distinto do release API/web e mantenha seu gate estrito inalterado.
- Fixar o pacote como uma unidade coerente de SHA, CI, schema, imagens e serviços, com ordem de migrations e recuperação compatíveis.
- Separar publicação dos binários da ativação de destino, rotina, retenção e operações externas.

**Non-Goals:**

- Alterar ou relaxar a allowlist, o classificador ou o workflow API/web vigente.
- Transformar o workflow do bridge de suporte/inventário em workflow de deploy.
- Implementar, executar ou autorizar migrations, deploy, uso de credenciais, backup remoto ou ativação em produção.
- Reimplementar a prova local de restore que A está desenvolvendo.

## Decisions

**Decisão substitutiva autorizada pelo proprietário em 01/12/2026:** preparar localmente a candidata conjunta pelo canal B1, com paths exatos reconciliados da base ad2e7ec1 e blobs extraídos do SHA final. Esta decisão substitui a vedação de pacote misto das decisões 2/5/7 apenas nesta transição coordenada: incluir hotfixes de upload/financeiro, carteira finita, bindings/Rclone e backup global integrados em main fb404f89. Preservar sem alteração o gate API/web convencional; o canal B1 mantém CI/SHA/run/fingerprint/bundle e aprovação operacional obrigatórios. A cadeia explícita agora termina em 20261201_0133, incluindo as sete revisions após 0126. Não copiar credenciais nem ativar backup/Rclone; conversão da carteira real continua separada. Autorização atual cobre implementação local e CI, sem dispatch operacional ou escrita no host. A lista candidata não permite prefixos genéricos nem renovar a base para esconder arquivos.

1. **Canal separado, sem ampliação implícita de API/web — aprovado pelo proprietário em 29/11/2026.** A unidade global de backup SHALL usar um fluxo protegido dedicado, com paths exatos e gates próprios. O fluxo API/web SHALL permanecer inalterado e continuar recusando migrations, Compose, workers e paths desconhecidos. O bridge de inventário permanece somente leitura e não se torna workflow de deploy. Essa decisão preserva o contrato vigente e separa o release de aplicação da transição de schema e serviços.
2. **Unidade candidata e ordem de schema.** O bundle futuro deverá vincular API, web (painel de backup) e worker ao mesmo SHA. Após CI e inventário revisado, verificar a revisão inicial `20261113_0126`, aplicar explicitamente 0127, 0128 e 0129 em ordem pela imagem `migrate` do mesmo SHA, confirmar `20261128_0129` e só então iniciar imagens compatíveis. O target `backup-worker` pertence ao bundle do worker; `api-runtime` permanece sem os utilitários especializados.
3. **Compatibilidade e rollback.** A migração é expansão aditiva e o rollback de código conserva as tabelas. O fluxo não executa downgrade automático nem restaura o banco ativo como compensação. Se a revisão mudou, a migration falhou ou o binário anterior não for compatível, parar e preservar evidência; recuperação de schema requer gate próprio. O teste de downgrade 0129 continua obrigatório para provar recusa quando existem operações/auditoria.
4. **Ativação independente da publicação.** Publicar imagens não configura destino nem habilita o scheduler. A rotina permanece inativa até as tasks de destino/custódia, capacidade, ensaio isolado e recuperação terem evidência aprovada. A decisão de restore local sintético já permite avançar a prova local; ela não substitui os gates de host/produção.
5. **Recortes sem mistura silenciosa.** A interface geral #458, o modal de upload #460 e a carteira finita são candidatos API/web separados quando seus paths exatos forem aprovados. #443 inclui alterações no painel `/admin/platform` compartilhado com #458; o painel de backup deve entrar somente junto da API/schema que o atende. Não publicar o snapshot misto de 199 paths como uma única unidade sob o manifesto atual.
6. **Propriedade exclusiva dos paths compartilhados — aprovada em 29/11/2026.** `frontend/app/admin/platform/page.tsx` e `frontend/app/admin/platform/platform-console.module.css` pertencem somente a B1. W1 os exclui; B1 integrará o redesign da Plataforma junto do painel de backup. Isso acompanha a decisão anterior do proprietário de reelaborar “Plataforma” quando o backup sair e evita exceção por hunk ou dois allowlists concorrentes para os mesmos paths.
7. **Allowlist por SHA da fonte.** `path-allowlists.md` fixa listas exatas para os heads observados em 29/11/2026 e registra a merge-base de cada fonte. W1 usa `ad2e7ec171657862b6293be5260c912c47a5c815`; B1 #443 usa `f3a7f04f8b5f992ddc57d25027788326f3bcf89b`. Bases diferentes não impedem enumerar o diff de cada PR; não se atualizam branches por inferência. A unidade integrada SHALL partir do `main` então revisado, recalcular paths e blobs no SHA candidato e parar em conflito, divergência ou path não permitido. O manifesto não autoriza merge ou release.
8. **Identidade exata da evidência CI.** O manifesto de origem B1 SHALL registrar separadamente `ci_run_id` e `ci_run_attempt` retornados por `verify_main_ci_evidence.py`, além do SHA já vinculado ao candidato. A validação do manifesto SHALL exigir igualdade desses campos com os outputs do job `validate-source`; ausência, tipo inválido ou divergência SHALL falhar fechado. O bundle continua vinculado pelo digest do manifesto, herdando essa identidade sem duplicá-la, e o resumo de revisão SHALL distinguir o run B1 do run/tentativa de CI, do fingerprint de capacidade e do SHA-256 do bundle.

## Fluxo candidato do workflow B1

O workflow será novo e acionado somente por `workflow_dispatch` em `main`; não alterará `production-app-release.yml` nem transformará o bridge de suporte em deploy. O run fixa `source_sha` no commit do dispatch, exige igualdade com `GITHUB_SHA`, commit completo alcançável em `main`, manifesto B1 correspondente e CI obrigatório concluído com sucesso exatamente nesse SHA.

1. `validate-source` verifica ref, SHA, allowlist/blob manifest e resultado de CI; divergência ou ausência falha antes de qualquer escrita.
2. `build-bundle` faz checkout imutável do SHA e constrói os targets `migrate`, `api`, `web` e `backup-worker` para as arquiteturas contratadas. Publica imagens somente por digest e registra no manifesto run ID, SHA e digest de cada serviço/target; tags mutáveis não são consumidas na etapa de release.
3. `review-inventory` consome o recibo de capacidade do canal separado, somente-leitura, e exige que fingerprint e SHA do inventário correspondam ao resumo do release. Este job não invoca deploy nem aplica migrations.
4. `release-approval` fica associado ao ambiente GitHub `global-backup-release`, com o proprietário como revisor obrigatório e sem bypass administrativo. O resumo que recebe o gate inclui SHA, run B1, run/tentativa CI, paths/blobs, evidência CI, digests, fingerprint, SHA-256 do bundle, schema esperado, sequência e plano de recuperação. Nenhum gate é aprovado por código local ou por autorização genérica anterior.
5. `apply-schema` roda somente depois da aprovação do ambiente e do preflight operacional próprio; verifica `20261113_0126`, usa a imagem `migrate` pelo digest do bundle, aplica 0127 → 0128 → 0129 e confirma `20261128_0129`. Qualquer divergência interrompe a execução e conserva o schema existente.
6. `publish-compatible-services` inicia API, web e worker pelos digests do mesmo run, verifica saúde/paridade de versão e confirma que destino e scheduler continuam inativos. Falha após expansão preserva schema/dados e não faz downgrade nem promove restore do banco ativo.

Ativar destino, retenção/prune, restore operacional ou timer diário fica fora deste workflow e continua condicionado às tasks 4.1–4.4 e autorização específica para aquela operação. Em 30/11/2026, o ambiente GitHub `global-backup-release` foi configurado com `conradodeita` como revisor obrigatório, sem bypass administrativo e com branch `main` como única origem permitida; o registro verificável está em `validation.md`. Essa configuração prepara o gate, mas não despacha o workflow nem altera produção.

## Riscos / Trade-offs

- [Migração concluída e release de serviço interrompido] → preservar schema expandido, manter rotina inativa e exigir plano versionado de recuperação antes da janela; não fazer downgrade ou restore da base ativa automaticamente.
- [Workers incompatíveis podem processar fila ou scheduler cedo] → parar e confirmar writers Markina segundo o contrato de migration, iniciar o worker do mesmo SHA e comprovar a flag/estado inativo antes de habilitar rotinas.
- [Mudança do escopo pode alcançar artefatos/serviços alheios] → allowlist de paths/serviços exata, fingerprint do inventário e revisão humana vinculados ao SHA; nenhum prefixo genérico.
- [Bridge de suporte confundido com release] → manter `backup-capacity-inventory` somente leitura e testado separadamente; não encaminhar seu recibo como autorização de deploy.
- [Restore de teste pode deixar cópia ou recibo] → usar somente o snapshot mais recente validado, sem fallback, com recursos isolados e cleanup verificado em sucesso/falha/cancelamento; persistir apenas o mínimo sanitizado aprovado.

## Migration Plan

1. Aprovar esta arquitetura e fechar em OpenSpec o contrato do workflow, inventário, rollback, sequência de serviços e allowlist exata antes de código.
2. Em CI no SHA exato, executar contratos dos quatro escopos: API/web, backup global, migrations/PostgreSQL e imagem `backup-worker`. Construir/smoke do worker para as arquiteturas declaradas, verificar pins/licenças e demonstrar que `api-runtime` não recebe Restic/Rclone/cliente PostgreSQL extra.
3. Em PostgreSQL descartável, atualizar 0126 → 0127 → 0128 → 0129, testar constraints/ownership, restore sintético integral e a recusa do downgrade com dados operacionais; limpar todos os recursos/recibos temporários e guardar evidência mínima sanitizada.
4. No futuro procedimento autorizado, fazer inventário e backup recuperável do estado anterior; aplicar migrations em ordem com imagem `migrate` do mesmo SHA; confirmar revisão e compatibilidade; só depois publicar API/web/worker selecionados. Falha antes do schema não inicia serviços; falha após expansão preserva o schema e desativa operações novas até correção compatível.
5. Manter scheduler e destino inativos até aprovação separada das tasks globais. Nenhum passo operacional deste plano foi executado.

## Open Questions

- A decisão de manter B1 separado de W1 foi aprovada em 29/11/2026. O fluxo candidato e o ambiente estão especificados nesta seção; a configuração real e os gates de aprovação seguem pendentes de implementação/revisão e não alteram o contrato de schema acima.
- Antes da unidade integrada, confirmar que cada fonte foi aprovada/revisada, partir do `main` remoto então vigente e refazer a comparação de paths/blobs e a prova de conflitos. Não reutilizar os SHAs deste snapshot como se fossem o candidato final.

## Reconciliação com main integrada — 01/12/2026

A base de continuação é cf8f9d88, com #443 integrada e schema corrente 0132. As referências anteriores a 0129 permanecem como histórico e são substituídas para o candidato atual pela cadeia 0126 → 0127 → 0128 → 0129 → 0130 → 0131 → 0132. A imagem migrate pertence ao mesmo SHA e não aplica downgrade. O gate local de migration não comprova writers parados, flags ou autorização operacional; essas provas pertencem ao executor/preflight e permanecem pendentes.

O draft anterior de workflow prepara e revisa bundles, sem executar apply-schema ou publish-compatible-services. Continuar essa preparação não fecha 3.3a nem autoriza publicação: o executor mutável exige identidade/configuração/backup/quiescência aprovados e contrato concreto revisado. Neste recorte, concluir identidade do bundle, corrigir contextos de build para backend e confirmar labels de revisão/target e plataforma antes de save; manter ausente qualquer SSH ou comando de deploy.

A allowlist B1 passa a comparar com ad2e7ec1, imediatamente anterior à integração #443, e enumera somente seus paths e os controles B1 explicitamente revisados. Fontes W1 antigas continuam históricas e não entram no candidato B1. O hotfix upload foi adiado pelo proprietário: nenhum delta seu será portado neste trabalho. Sua reconciliação continua necessária antes de substituir os serviços em um release operacional.

## Entrada do executor no host — verificação de imagens importadas

O primeiro gate reutilizável do executor consome ReleaseBundleReceipt emitido pela verificação do pacote, com digest do bundle, SHA/run, manifesto e quatro Image IDs. Recebe somente os quatro resultados de inspeção local, indexados por papel. Reutiliza a validação de plataforma/labels de imagem e exige igualdade do ID observado com o do recibo. Não aceita somente tags ou stdout de docker load; não importa, remove, inicia ou publica imagens. O adapter futuro deverá inspecionar pelos IDs aprovados, sob o lock de release, antes de quiescência/migration. Esse gate puro não autentica recibo fabricado por código: sua origem deverá ser a verificação do pacote e não input JSON do usuário.

O inventário de capacidade aprovado não enumera todos os escritores/configuração efetiva. O bridge existente é API/web-only e não contém contrato de parada/paridade para o conjunto de writers do B1. A definição concreta do adapter mutável continua bloqueada enquanto não houver inventário revisado de identidades de escritores, modelos efetivos dos serviços, plano de drenagem/quiescência, backup recuperável e recuperação de código compatível. Não preencher essas lacunas com um booleano simulado, generic compose up/down ou configuração antiga. O gate local de imagens pode avançar independentemente sem alterar produção e sem fechar tasks3.3a/3.4.

## Modelos e parada graciosa — continuação 01/12/2026

O inventário direto somente leitura está em writer-runtime-inventory-20261201.md. Os seis escritores são api, worker, preview-adjustment-worker, face-search-worker, face-index-worker e face-maintenance-worker; API/web usam modelos de hotfix financeiro, worker usa modelo de hotfix upload e consumidores têm outras origens. Não usar um projeto Compose único como identidade.

A comparação semântica existente será separada de sua guarda de escopo para reutilização local B1. A entrada pública API/web preserva sua restrição e a classificação mutável do bridge permanece inalterada. Uma entrada de prova exclusivamente B1 exige papel entre os seis escritores e container/image/project exatos do plano antes da comparação. Isso não cria comandos de parada, deploy ou migration no bridge. A coleta no host só resolverá modelos declarados seguros e devolverá digests/códigos, sem conteúdo Env.

O worker de ajuste atual não possui handler de parada; acrescentar Event e SIGTERM/SIGINT como nos consumidores existentes. O sinal apenas solicita saída; process_one atual termina normalmente, erros continuam no tratamento existente e espera ociosa usa Event.wait. Não adicionar timeout/kill ou cancelar operações de mídia como compensação. A prova local não demonstra que a imagem publicada já tem esse comportamento; runtime e compatibilidade precisam de gate antes da drenagem operacional.

## Diagnóstico complementar de environment — somente leitura

Após o merge #469, a próxima coleta deve explicar semantic_mismatch_environment sem relaxar o comparador. Comparar em memória no host a composição de defaults da imagem e environment do modelo com o Env efetivo. Emitir somente identidades, nomes de chaves reconhecidas/categorias de presença ou diferença e contagens; nunca valores, configurações brutas ou hashes individuais de segredos. Conferir modelo/projeto/imagem/container exatos, origem declarada e resolução de perfis/interpolação; falhar fechado se fonte insegura ou estado derivar. Não corrigir Env/modelos privados, reconstruir containers nem instalar operador durante o diagnóstico. Evidência de diferença não escolhe automaticamente qual configuração deverá prevalecer. A reconciliação antes de mutação e o contrato de drenagem continuam gates de 6.4.

## Preparador puro da adoção B1 — implementação local

Reaproveitar a tradução estrita de inspect para Compose da adoção existente. Extrair somente a parte comum da tradução; a entrada pública API/web mantém a allowlist api/web e o projeto original. A entrada B1 exige papel entre os seis writers, projeto markina-gallery ou derivado aceito, IDs exatos de container/imagem, igualdade da imagem inspecionada e SHA-256 prévio da configuração efetiva. Exigir Running=true e Health=healthy. O fingerprint reutiliza Config/HostConfig/Mounts/NetworkSettings, sem incluir logs/horários voláteis de health.

O modelo proposto preserva os valores efetivos; não preenche TOTP a partir de modelos históricos e não altera hostname/cgroup para satisfazer defaults. Campos desconhecidos ou não traduzíveis são recusados pelo mesmo contrato da adoção existente. Executar a prova semântica pura depois da tradução. Nenhum comando Docker, SSH, arquivo ou API é acionado pelo preparador.

O resultado conserva o documento privado em memória, fora da representação textual padrão; resumo serializável contém apenas identidade, fingerprints de objetos completos e status review_required, resolução Compose pendente e instalação não realizada. Entregar cópias defensivas do documento/resumo para evitar que alteração do chamador invalide a evidência preparada. Não fornecer CLI de dump/instalação nem transportar esse objeto ao GitHub/Console. A futura operação deverá executá-lo no host, resolver o resultado pelo Compose, revalidar o runtime e obter os gates operacionais antes de gravar um modelo protegido. A tradução local não é aprovação, snapshot instalado ou quiescência.

Incluir os testes sintéticos do preparador no passo existente de contratos locais B1 da CI; não criar workflow operacional nem alterar jobs de deploy/aprovação para executá-los.

## Resolução independente de modelos B1 — validação local

O coordenador de resolução recebe a proposta em memória, o inspect atual e uma função explícita de resolução Compose. Antes da fronteira, regenerar a proposta com os pins anteriores e conferir igualdade dos documentos/resumos; após a fronteira, repetir essa conferência para detectar mudança do runtime fornecido. Isso não coleta o host automaticamente: o futuro caller protegido deve fornecer inspect fresco e a exclusão mútua operacional própria.

Reutilizar _escape_compose para preservar valores literais com dólar. O resolver recebe somente JSON escapado em memória e retorna documento resolvido; nenhuma instalação ou CLI mutável será adicionada. Exigir exatamente um serviço com nome/projeto/imagem fixados, top-level limitado a name/services/networks/volumes e a prova semântica existente sobre os campos resolvidos. Erros da fronteira são sanitizados; não retornar stderr/configuração privada. O resultado conserva review_required/installation=not_performed e registra compose_resolution=verified, sem mudar os gates de 6.4. Testes com Compose real usam config --format json por stdin, fixtures exclusivamente sintéticas e nenhuma criação de recurso Docker; não substituem a futura prova no host.

A saída config do Compose mantém escapes de dólar para permitir nova serialização; reaproveitar _decode_compose_literals somente nessa saída, como no resolvedor API/web existente. A entrada do resolver é JSON fonte escapado e sua saída é o documento bruto de config; não aceitar documento já decodificado como contrato equivalente. Habilitar a prova real de config no passo CI B1 existente com PYP_RUN_B1_COMPOSE_CONFIG=1; sem instalar modelos nem acionar daemon/criar recursos.

## Prova direta no host — somente leitura autorizada

Executar os blobs bridge/runtime do SHA main e7ff07f3 (CI 46754449290 aprovado) em memória via stdin SSH no host já comprovado, sem instalar código. Fixar os quatro IDs/imagens do inventário e recusar drift ou host diferente. Inspect/image inspect pelo socket Docker local explícito; propostas privadas em memória e Compose config por stdin com env-file /dev/null, ambiente mínimo e diretório fixo /opt/markina-gallery/docker. Reobter inspect depois da resolução e conferir identidade, Running/healthy e fingerprint completo Config/HostConfig/Mounts/NetworkSettings. Saída só com status review_required, fingerprints, versões de ferramentas e códigos de erro constantes, sem stdout/stderr/configuração brutos. Não adquirir lock de deploy, gravar modelos privados, criar recursos ou executar commands de aplicação. Um resultado positivo prova representação no instante, sem provar quiescência, aprovação de adoção ou capacidade de publicação.

Limitação reproduzida no primeiro ensaio: os quatro containers têm MemorySwap positivo igual ao dobro de Memory, recusado pelo tradutor como opção não suportada. Acrescentar representação explícita memswap_limit preservando o número efetivo, sem alterar o runtime. Comparação semântica exige igualdade exata; quando omitido/zero no modelo, o contrato Docker é total de 2*Memory se Memory positivo, senão zero. Aceitar -1 explícito (swap ilimitado) ou quantidade não negativa, nunca booleano/fracionário/negativo diferente de -1; limite positivo exige Memory positivo e total >=Memory. Valores MemorySwap ausentes em fixtures antigas representam zero quando não há Memory. Fonte: https://docs.docker.com/reference/compose-file/container-spec/#memswap_limit. Revalidar pins e regressões do bridge; essa tradução não permite alterar o valor para obter aprovação. Prova com código local não integrado deve declarar essa origem separadamente da main aprovada.

## Instalação privada dos quatro modelos B1 — contrato aprovado em 02/12/2026

Escopo exato: preview-adjustment-worker, face-search-worker, face-index-worker e face-maintenance-worker. O instalador recebe SHA completo aprovado e binding esperado dos quatro runtimes, exige root/Linux e diretório B1 fixo /var/lib/markina-gallery/b1-writer-models. Nenhum destino arbitrário na CLI. Sob lock exclusivo local, coleta inspect/imagem por IDs esperados, prepara e resolve em memória pelos helpers existentes, exige saúde/configuração estável e os quatro papéis exatos. Revalida o conjunto antes da publicação; qualquer drift recusa sem publicar.

Destino imutável <sha>/<runtime-digest>/, raiz/diretórios root:root0700 e arquivos regulares root:root0600 sem symlink/hardlink. Validar ancestrais privados existentes; staging irmão exclusivo no mesmo filesystem, escrita O_EXCL/O_NOFOLLOW, fsync e renameat2 RENAME_NOREPLACE. Preservar staging em falha sem cleanup destrutivo automático. Destino existente é recusa, não sobrescrita/reparo. Conteúdo privado permanece no host; somente recibo allowlisted de SHA/binding/model hashes/identidades/status pode sair. Modelo gravado deve usar escape de literais Compose e conservar o modelo resolvido aprovado. O recibo não concede instalação operacional, quiescência ou aprovação de deploy.

Este recorte não executa Docker mutável, troca Env/secret, migrations, parada/restart, ponte API/web, ponteiro ativo ou instalação remota. A integração operacional futura deverá fixar SHA/CI/bundle/inventário/aprovação e revalidar o binding sob o lock de release antes do uso. A raiz B1 precisa ser provisionada por autorização operacional própria; ausência falha fechado. Testes usam somente fixtures em diretório próprio, com root Linux quando necessário; validar dados privados ausentes de erros e drift antes do publish.

## Coordenador local de quiescência B1 — 02/12/2026

Implementar coordenador com callbacks de observação/modelo, SIGTERM, contagem de sessões e relógio/espera, sem comandos shell/CLI/SSH. Recebe os seis bindings esperados exatos (role/container/image/fingerprint), todos inicialmente running/healthy e com atestado de handler gracioso obtido pelo adapter operacional futuro. Antes de qualquer sinal, revalidar todos os modelos pelo callback existente do caller, sem aceitar snapshot simples como aprovação. O runtime real do ajuste continua sem handler; adapter MUST recusar até transição explicitamente autorizada.

Primeiro sinalizar somente API, aguardar saída normal de código0; só depois sinalizar os cinco consumidores e aguardar saídas normais. Nunca enviar SIGKILL, docker stop com kill automático, reiniciar processos ou alterar filas/leases. Conferir identidade/configuração em toda observação e recusar extra/ausente/drift/restart/OOM/código não zero. Timeout monotônico positivo explícito por fase, limitado a1800s; timeout é recusa e preservação, não autorização de matar. Interrupção/erro depois do primeiro sinal produz recibo sanitizado de falha com roles já sinalizados; caller operacional deverá persistir recibo, manter lock comum e apresentar plano de recuperação, sem auto-restart.

Após todos parados, exigir contagem inteira zero de outras sessões cliente no banco alvo (exceto observador) e revalidar que continuam parados. Não terminar sessões ou inferir quiescência por fila vazia. Callback de sessões indisponível/negativo/bool/sessão residual recusa. O callback deve cobrir todos os clientes, não somente os seis containers. Retornar prova local com identidades/roles e statusverified sem credenciais; a prova não é autenticada por si mesma, não substitui gate SHA/CI/bundle/backup/aprovação nem concede migration. Este recorte não instala nem executa adapter no host; limites de manutenção/tráfego e transição do ajuste continuam tasks operacionais abertas.

## Pré-condição local da transição legada — aprovada em02/12/2026

O proprietário autorizou preparar localmente a exceção inicial proposta. Antes de qualquer futuro SIGINT, exigir manutenção confirmada, os cinco outros writers parados, contagens inteiras zero de ajustes queued/processing e de transações, e binding exato do ajuste legado. Esta função pura apenas valida a amostra e retorna elegibilidade, sem sinalizar, aguardar, alterar restart ou autorizar deployment. O adapter futuro precisa coletar e revalidar as provas sob lock imediatamente antes do sinal; elegibilidade por JSON não autentica estado real. SIGINT/exit130 fica restrito à futura transição legada explicitamente aprovada, sem modificar coordenador normal SIGTERM/exit0.

### Fluxo local separado da transição inicial legada

A função de transição usa callbacks, sem CLI/SSH/Docker. A imagem legada permitida é exclusivamente sha256:4543cd64f29b037fe1cae2a9c7ab546030aba3d19742e8d0a494f6b34eae30f8; bindings completos do container/configuração são recebidos explicitamente. Callback de observação deve devolver manutenção, conjunto dos cinco writers parados, contagem de fila queued/processing, transações abertas e estado do ajuste. Reutilizar validate_legacy_preview_idle para o gate de ociosidade; nunca passar o legado pelo coordenador normal como se possuísse handler.

Aguardar fila/transações por deadline monotônico explícito positivo até1800s, exigindo identidade/configuração/saúde/restart estáveis e nenhum OOM. Recoletar a prova imediatamente antes do único SIGINT; se fila ou transações reaparecerem, voltar à espera sem sinal. Depois do envio, não repetir nem escalar: aguardar saída130, sem restart/OOM/drift, e exigir manutenção/produtores parados/fila/transações ainda vazias. Timeout/erro/interrupção produz recibo sanitizado com sinal tentado, sem auto-restart/rollback ou limpeza de leases. Retorno indica somente legado encerrado e migration_authorized=false. Não recriar serviço ou iniciar imagem corrigida neste recorte; o deploy compatível do novo worker permanece gate independente. Callbacks futuros são fronteiras confiáveis do adapter protegido e precisam lock comum, observação autenticada e recibos persistidos; fixtures/JSON não provam estado do host.
