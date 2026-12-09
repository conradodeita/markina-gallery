# Design

## Context

A main conferida é `c72f40ec`, aplicação em produção `b24e76e0`, schema 0135. A monitoração real foi exclusivamente de leitura e foi encerrada após a consulta acompanhada concluir em 10 minutos. O proprietário autorizou preparar/testar correção local e priorizou clique no rosto com vários clientes. Ver `validation.md` para fatos e limites.

Os contratos de runtime e clique estão em changes ativas ainda não consolidadas (`productionize-facial-search`, `simplify-mobile-gallery-face-search`, `integrate-private-facial-filter`); este trabalho os refina, sem executar tarefas históricas supersedidas de rollout/homologação. O lookup de memória conectado não estava disponível; a investigação se apoia no código e nos recibos atuais.

## Goals / Non-Goals

**Goals:** reproduzir as falhas em dados sintéticos; preservar o consumidor após erro secundário de lease; corrigir ordem de locks comprovadamente circular; diminuir custo repetido de consulta com guardas completos e validar clientes concorrentes por região.

**Non-Goals:** alterações de schema, UI, modelos/pesos, limiares, retenção, rate limit, política de saturação, recursos ou prioridade entre origens. Não recuperar o lote de fotos anterior nem alterar o worker RawTherapee. A publicação antes excluída foi autorizada posteriormente pelo proprietário; ver `publication.md`.

## Decisions

1. Registrar primeiro regressões de banco/lease e medir o caminho real do worker, com fixtures sintéticas e resultados esperados independentes da implementação. SQLite pode proteger handlers, mas não comprova locks PostgreSQL. Um teste de volume que omite o callback de autorização não comprova latência integral.
2. Tratar a perda de lease secundária na fronteira de erro. Fazer rollback antes de nova tentativa de persistência; não usar claim obsoleto para cancelar ou reabrir um job cujo estado mudou. Erros de tenant/autorizações preservam a negação existente. Reaproveitar a disciplina de claim e o orçamento atuais.
3. Reproduzir a disputa search/retenção com duas sessões e barreiras antes de alterar a ordem de lock. O probe sintético confirmou o ciclo worker job→request e retenção request→job com DeadlockDetected; não prova isoladamente a causa de todos os incidentes. A expiração por região também revelou autoflush com região removida antes do estado terminal, violando o constraint vigente. Corrigir a ordem dos locks e essa transição atômica, sem afrouxar o constraint; registrar as fronteiras verificadas.
4. Consolidar as leituras redundantes de lease/origem/política/rollout/foto em uma consulta SQL por rosto. Não usar cache ou janela de tolerância: cada callback continua lendo o banco, bloqueando o job com FOR UPDATE e conferindo o prazo UTC. Extrair os predicados de request/foto já existentes para reutilização na comparação e na validação final; manter calibração de produção e representação infantil legada nos validadores especializados. A conferência final continua sem cache, antes de publicar. O engine mantém seu guarda de escopo existente e a paginação de 128 embeddings.
5. Preservar os testes existentes de cancelamento durante decrypt, lease vencido, snapshot, índice substituído e tenant estrangeiro. Acrescentar clique concorrente com guardas reais. Registrar SQL/duração/throughput separadamente; teste local não prova SLO ARM ou aceitação em produção.

## Risks / Trade-offs

- [Leitura reaproveitada ficar obsoleta] → invalidar por fronteira de transação/progresso e revalidar o escopo e os candidatos antes da publicação; testes de revogação no meio da execução.
- [Handler ocultar falha persistente] → preservar categoria sanitizada/tentativas e distinguir perda legítima de claim de falha de negócio. Não transformar busca falha em sucesso.
- [Teste de concorrência instável] → barreiras determinísticas e timeout limitado, sem sleeps como mecanismo principal de reprodução.
- [Tempo de CI/local diferente de ARM] → publicar somente as medições observadas; manter gates de produção separados.

## Migration Plan

Nenhuma migração. A autorização inicial cobria exclusivamente desenvolvimento e testes locais; a janela de integração/publicação foi solicitada depois pelo proprietário. A execução continua condicionada a CI, revisão do ambiente production, inventário atual e plano que preserve fotos, débitos, workers e vizinhos. Sincronização e arquivamento aguardam revisão humana.

### Publicador específico da correção

A execução prepare `48287679240` falhou antes de criar candidatos. Reprodução local confirmou que BuildKit interpreta `FROM sha256:<image-id>` como repositório remoto `library/sha256`, mesmo com pull=false. Corrigir a referência por tag local dedicada, derivada do ID inventariado, conferindo a identidade antes e depois da marcação; nenhum pull, dependência ou imagem-base diferente é autorizado. A tag serve somente ao preparo e não altera serviços ativos.

- Reusar imagens exatas de API, search, maintenance e index; aplicar somente o patch revisado dos cinco módulos sobre os fontes efetivos de cada imagem, sem substituir o restante desses fontes, pip/apt/model assets ou entrypoint. Os hashes originais são fixados e a aplicação do patch é conferida antes do build. O preparo nativo usa Docker build com network=none e sem volumes/segredos, compara camadas e configuração da imagem e importa os módulos em contêiner isolado read-only. A lista/hashes dos módulos não alterados e dos assets devem permanecer iguais.
- Separar prepare (imagens), inventory (somente leitura), publish e recovery por workflow protegido no environment production, SHA integrado, CI push/main e fingerprint. Manter lock global e journal próprio; não afrouxar publicadores históricos.
- Na publicação, revalidar inventário, ausência de consultas/jobs ativos, pausar API e parar somente os três consumidores faciais com SIGTERM cooperativo sem SIGKILL, mantendo a política original de restart. Revalidar filas antes da troca. Os cleanups futuros permanecem na fila.
- Reconstruir apenas os contêineres-alvo com configuração/HostConfig/mounts/redes originais e a imagem candidata. Reter originais parados; API retorna por último e o proxy existente recebe somente reload. Comparar peers antes/depois e exigir saúde/HTTP/schema 0135.
- Recuperação usa IDs do journal e seu próprio inventário/fingerprint, sem reutilizar cegamente publish nem apagar originais/candidatos/filas. Serviços fora da allowlist, em especial RawTherapee, não podem ser parados ou atualizados.
- API pode encerrar com 0 ou 143 após SIGTERM cooperativo do Uvicorn; consumidores faciais exigem 0. Timeout não autoriza SIGKILL. Falhas após efeitos exigem inventário/revisão próprios de recuperação. O inventário inclui estado/restarts sem expor logs dos healthchecks, ambiente ou credenciais.
- Criar e conferir os quatro candidatos parados com nomes temporários antes da primeira parada. Verificar novamente a drenagem e o inventário sob o lock, excluindo dos vizinhos somente os IDs preparados. A troca usa os mesmos IDs após renomear os originais, sem nova criação após a parada. O journal vincula criação e ativação às identidades da operação.
- A única normalização adicional do fingerprint é `HostConfig.OomKillDisable=false` para o valor padrão observado `null`. Para o journal anterior à normalização, conferir os originais contra o hash histórico ou normalizado e o candidato contra a configuração normalizada do original. Candidato divergente só pode ser abandonado pela recuperação se ainda estiver no estado created, com imagem, nome, marca e intenção de criação conferidos. Quando a recuperação já aconteceu, verificar os quatro originais e o HTTP sem repetir os efeitos. O fingerprint dessa verificação usa o estado atual dos vizinhos e precisa continuar válido na execução.
