## Context

Produção usa imagens diferentes: API `c0aed86f943e`, web `d9dfa2dae369`, worker geral `41694aabf225`. Checkout remoto `492c141c` não comprova código das imagens. Web build ID `hB_PJ4aOTneBfiVKmE2ih`. Worker geral encerrou por `DeadlockDetected` ao bloquear `photo_folder`, sem OOM, restart policy `no`. Logs correlacionados mostram PUT source 503 a cada aproximadamente 15 segundos, demais leituras 200. O lote permanece na aba original e não deve ser reenviado sem conferir persistência.

## Goals / Non-Goals

Restaurar consumo durável das prévias e eliminar a lista repetitiva de carteira ilimitada. Não atualizar dependências, schema, recursos SaaS, política financeira, modelos ou terceiros.

## Correção do resumo visual após lote grande

No lote de 1910, o resumo usou firstFailure.index=54 apesar de 1909 fontes prontas e uma receiving. O laço já continua após erro; preservar esse fluxo, concorrência, retries, identidade e autorização. Acrescentar contador local incrementado somente depois de uploadJpeg resolver, antes da leitura auxiliar de créditos. Em falhas finais usar esse total confirmado, não posição/índice ou tamanho do lote. A mensagem SHALL dizer envio encerrado com pendências e distinguir total confirmado de arquivos sem confirmação. Quando todos os envios estiverem confirmados e apenas fechamento falhar, informar fechamento pendente. Não criar retry, alterar fonte pendente ou mudar backend neste patch. Fonte web corrente é a primeira imagem hotfix 608eb208; reconstruir a mesma fonte bfe511f8 mais os patches web isolados desta branch, sem incorporar mudanças backend da branch ao artefato web.

## Decisions

1. Recuperação imediata usa o container parado original, sua própria imagem, ambiente e mounts. Alterar somente restart policy para `unless-stopped` e iniciar somente esse container. Isso contém a falha não tratada sem publicar o worker novo da API. Registrar configuração anterior e comando inverso. Não criar segundo consumidor.
2. Patch web parte dos bytes/fontes comprovados da versão implantada; manter resumo ilimitado único, filtrar itens ilimitados e preservar erros/pendências. Não remover validação autoritativa de créditos.
3. Não misturar hotfix com PRs 441/443, executores anteriores ou integração. Sem merge automático. Código, operação e evidências ficam na branch exclusiva.

## Risks / Trade-offs

Restart policy recupera o processo após falha, mas não evita todos os deadlocks. Verificar logs, consumo e estabilidade antes de afirmar resolução; se houver falha persistente, investigar em vez de aumentar capacidade ou liberar upload sem consumidor. Atualizar somente web exige breve recriação desse serviço; aguardar término do lote antes de recarregar a aba. Não prometer ausência absoluta de indisponibilidade.

## Migration Plan

Sem migration. Domínio existente `markina.pickyourpic.com.br`, nginx `127.0.0.1:8080`, web interna 3000, API interna 8000, PostgreSQL/Redis internos. Recuperação worker não publica portas nem reinicia outros serviços. Rollback inicial: `docker update --restart=no markina-gallery-worker-1`; parar o worker somente se necessário e após avaliar jobs ativos. Web deve manter imagem anterior por digest e sua configuração efetiva.

## Open Questions

Comprovar origem exata da web, totais finais do lote, integridade das fontes/derivados e ausência de novos deadlocks. Não marcar validação integral enquanto houver fotos pendentes.

## Revisão após reprodução do novo lote

### Terceira reprodução: lote de 240 após segunda publicação

O servidor confirmou 240 registros, 238 análises ready, 2 receiving, 238 jobs convencionais concluídos; ajuste opcional com 212 ready e 3 failed, sem registro de ajuste para 23 fotos. Worker geral e indexador voltaram a encerrar por deadlocks. O proprietário excluiu a pasta para teste futuro; não recuperar nem reenviar esses arquivos automaticamente.

Os logs PostgreSQL registram dois ciclos ainda ausentes dos testes anteriores: (a) gerador/enqueue segura ParentGallery e aguarda PhotoFolder enquanto cadastro segura PhotoFolder e o INSERT PhotoAsset precisa KEY SHARE em ParentGallery; (b) gerador segura Tenant FOR UPDATE enquanto aguarda ParentGallery e indexador que segura ParentGallery precisa KEY SHARE em Tenant ao inserir embedding. Novos testes PostgreSQL reproduziram ambos (baseline falha, variante NO KEY UPDATE permite FK), total de 13 testes passou. Não confundir isso com correção implantada.

Correção mínima a validar: cadastro adquire ParentGallery antes de PhotoFolder usando parent_id lido em consulta inicial sem lock e revalida a relação após bloquear; gerador usa NO KEY UPDATE na serialização da conta, mantendo exclusão com suspensão/encerramento e compatibilidade com FKs dos demais consumidores. Preservar os gates anteriores. Antes de publicar, validar essas fronteiras reais juntas e o fechamento concorrente; não ampliar limites, não desligar ajuste/facial e não trocar imagens de consumidores não afetados.

O recebimento da fonte também possui uma segunda transação após commit da análise receiving: antes de write_source, volta a bloquear somente PhotoFolder. Na carteira ilimitada não existe credit_operation para forçar commit antes de finalize_source; o INSERT facial_job acaba referenciando ParentGallery com a pasta já bloqueada. Essa segunda fase SHALL readquirir ParentGallery NO KEY UPDATE e conferir sua elegibilidade antes de PhotoFolder, preservando a barreira de arquivo/exclusão. Os três render_failed do lote de 240 coincidiram com deadlocks desse caminho (21:00:30, 21:07:48 e 21:13:22 UTC). A revisão inicial da terceira imagem cobriu apenas cadastro; não liberar teste humano antes de incluir essa segunda fase no patch API e nas evidências.

Em 30/11 às 15:15–15:18, o novo lote de 413 avançou além de 65 mas apresentou DeadlockDetected na API (criação da foto e PUT source) e no worker. O handler de geração tentou commit após erro SQL sem rollback, terminando em PendingRollbackError. A recuperação automática funcionou, porém não eliminou a causa e não valida o upload integral.

Fonte exato do runtime e DETAIL do PostgreSQL mostram ciclos entre o gate Tenant FOR UPDATE da API, locks de ParentGallery/PhotoFolder e inserts de media_derivative ou preview_adjustment. Esses inserts precisam de FK KEY SHARE na conta; o gate FOR UPDATE bloqueia essa referência. A função de gate já oferece no_key_update=True, documentado para manter serialização com encerramento sem bloquear KEY SHARE. A correção SHALL usar esse modo existente nos gates do upload (criação de ativo, recebimento da fonte, onboarding e reserva de crédito), preservando todas as validações. Não mudar política financeira ou publicar módulos SaaS de outra revisão. O patch deve partir dos bytes da imagem original da API, com hash conferido e lista limitada de diferenças. Não avançar com worker-only: não cobre o ciclo observado no ajuste de prévias.

A revisão independente encontrou ciclo adicional com lock explícito tardio: mesmo com NO KEY UPDATE na API, o gerador que já segura ParentGallery tenta Tenant FOR UPDATE na publicação. Portanto a correção combina os quatro gates API com antecipação de lock_payment_account para antes do primeiro require_media_photo em generate_derivatives, retirando a chamada tardia. Não alterar require_media_photo globalmente nem todos os consumidores. O handler SQL deve fazer rollback antes de persistir estado e preservar o erro original, evitando PendingRollbackError.

Construir imagens derivadas das imagens atuais da API e do worker geral, sem instalar dependências nem trocar outros módulos. Validar ciclos de FK e lock explícito tardio com PostgreSQL local sintético isolado e comprovar que encerramento de conta continua serializado, além de replay idempotente. Publicar somente API e worker geral, individualmente, com parada graciosa e rollback; preferir ponto sem requisição ativa ou término do lote para não acrescentar falhas de transporte. Não reiniciar web/ajuste/indexador por causa dessa publicação. Conciliar erros e ativos sem fonte ao final; qualquer retomada de arquivos depende da seleção pelo usuário e verificação prévia contra recebidos.
