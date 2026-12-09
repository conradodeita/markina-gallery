# Design

## Context

A main conferida é `c72f40ec`, aplicação em produção `b24e76e0`, schema 0135. A monitoração real foi exclusivamente de leitura e foi encerrada após a consulta acompanhada concluir em 10 minutos. O proprietário autorizou preparar/testar correção local e priorizou clique no rosto com vários clientes. Ver `validation.md` para fatos e limites.

Os contratos de runtime e clique estão em changes ativas ainda não consolidadas (`productionize-facial-search`, `simplify-mobile-gallery-face-search`, `integrate-private-facial-filter`); este trabalho os refina, sem executar tarefas históricas supersedidas de rollout/homologação. O lookup de memória conectado não estava disponível; a investigação se apoia no código e nos recibos atuais.

## Goals / Non-Goals

**Goals:** reproduzir as falhas em dados sintéticos; preservar o consumidor após erro secundário de lease; corrigir ordem de locks comprovadamente circular; diminuir custo repetido de consulta com guardas completos e validar clientes concorrentes por região.

**Non-Goals:** alterações de produção, schema, UI, modelos/pesos, limiares, retenção, rate limit, política de saturação, recursos ou prioridade entre origens. Não recuperar o lote de fotos anterior nem alterar o worker RawTherapee.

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

Nenhuma migração. Esta autorização cobre exclusivamente desenvolvimento e testes locais. Revisão, merge, build e publicação em produção desta correção exigem autorização específica, inventário atual e plano que preserve fotos, débitos, workers e vizinhos. Sincronização e arquivamento aguardam revisão humana.
