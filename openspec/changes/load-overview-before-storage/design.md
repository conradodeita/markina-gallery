# Design

## Context

A otimização anterior `fix-admin-overview-storage-latency` permanece publicada: três projeções de mídia e duas consultas de autorização em coleta fria, cache de 30 s por banco/tenant/raízes. Ela reduziu SQL, mas a coleta física continua síncrona no resumo. O novo pedido supersede somente a exigência anterior de chamada única para essa UI.

## Decisions

- `GET /admin/validation-summary` mantém o comportamento completo por padrão. `include_storage=false` omite somente a coleta física e devolve os mesmos campos de storage com bytes null/available false, além do COUNT rápido de fotos. Esse perfil representa medição não solicitada, não prova falha do volume.
- `GET /admin/photo-storage-summary` usa a mesma resolução de tenant administrativo e autorização, retorna apenas bytes/available e exige `Cache-Control: private, no-store`. Reutiliza `measure_owned_photo_storage` e seu cache existente, sem aceitar tenant ou caminhos em input.
- A Visão Geral requisita em paralelo o resumo rápido, storage e carteira. A resposta rápida desbloqueia o painel; cada região mantém seu estado e aborta requisições ao sair. Falha de storage não transforma o painel em erro nem exibe total parcial.
- Durante a leitura, o card mostra “Calculando…”. Depois mostra o total calculado ou “Indisponível”. O COUNT de fotos vem do resumo rápido. Nenhum valor é interpolado; não é contador em tempo real e não há polling contínuo.
- Não criar cache/worker/ledger ou remover o helper anterior. A manutenção é restrita à separação das chamadas e aos consumidores diretamente afetados.

## Risks / Trade-offs

A medição fria ainda pode levar segundos. O ganho esperado é desbloquear o restante do painel; não declarar redução do custo físico nem latência de produção medida por testes sintéticos. O cache de 30 s não é alterado. Sessão/capability continuam verificadas pelos contratos atuais.

## Migration Plan

Mudança aditiva de API, compatível com frontend antigo pelo default completo. Rollback da UI e API não exige dados/schema. Publicação apenas na candidata integrada revisada e pelo canal operacional compatível.
