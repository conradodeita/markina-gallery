# Candidata local integrada — 01/12/2026

## Origem e escopo

Branch `codex/backup-local-integrated-20261201`, worktree `C:/codex-data/worktrees/b1-model-adoption-local-20261201`. Base main `1bf4bb49afc02aac8dae30ffe5c54a7bc751644f`, com fechamento documental `eb25a97efe9f89d446f3928f9275a277a6b483da`. Main remota revalidada nesta etapa, sem alteração. Hotfixes de upload e filtros financeiros já pertencem à base pela #469; não foram reaplicadas imagens antigas nem reintroduzida carteira ilimitada como regra nova.

Carteira finita portada semanticamente de `codex/owner-finite-credits` (`a0582467`). Adapter/bindings portados dos arquivos implementados e ainda não commitados da worktree `C:/codex-data/worktrees/rclone-media-archive-provider-proposal/Photo Delivery`, branch `codex/integrate-rclone-media-archive-storage`, cujo HEAD documental é `b582863fda0314a4f4a4e5fe60dab3fd30001e87`. Esse HEAD remoto, sozinho, não representa a implementação local preservada. As duas origens permaneceram intactas.

Migration de bindings renumerada aditivamente para `20261201_0133`, após `20261130_0132`. Não reescrever a 0127 de backup. Inventário combinado: 140 tabelas, 116 tenant-scoped, 501 relações ORM; schema migrado com 498 FKs físicas e as três verificações suplementares existentes. Cadeia local de release e seu resumo refletem 0133; a allowlist operacional B1 não foi ampliada nem considerada aprovada para esta candidata.

## Resultado integrado

`scripts/prove_integrated_backup_media.py` terminou com exit 0 em **86,2 s**; etapa de mídia em 33,6 s. PostgreSQL 17.11, `pg_dump` 17.12, Restic 0.20.0 e Rclone 1.76.0 em Linux amd64. Esta duração é da fixture pequena; não é teste de escala nem SLA/RTO.

- Dois Tenants sintéticos no mesmo PostgreSQL: proprietário convertido localmente a finite, outro fotógrafo finite; concessão auditada de 3 créditos para cada um.
- Arquivamento real pelo catálogo, fila, claim, executor e adapter Rclone `crypt → local`, com configuração/chaves e backing separados por Tenant. SHA-256/readback, manifesto V2, remoção local após verificação e retorno dos mesmos bytes.
- Rota HTTP real do aplicativo com sessão persistida de cada fotógrafo: acesso sem sessão recusado, pedido aceito e replay retornando a mesma operação. TestClient não inicia serviços de startup; somente factories/sessão do banco sintético são injetadas e restauradas ao terminar.
- Recuperação inicialmente recusada pelo volume pequeno real `/dev/shm`: falha `insufficient_space`, reserva liberada, saldo 3 e nenhum débito. Retry explícito pelo proprietário, disponibilização íntegra e exatamente um débito de 2 créditos; saldo final 1 em cada Tenant. `PlatformOwner` preservado.
- Referência cruzada de catálogo recusada antes do transporte. Exclusão idempotente de um objeto de prova separado do catálogo vivo usa somente os dois arquivos exatos de mídia/sidecar.
- Identidades e catálogos sintéticos Drive e Rclone coexistem por Tenant. O roundtrip confere provider, objeto e manifesto; Drive sem referência de credencial permanece indisponível, sem fallback. **Não houve transporte Drive real**, OAuth, migração de objetos nem inferência de conta/raiz.
- Dump cifrado via Restic/Rclone, readback e restauração global intermediária; extração de A no alvo isolado mantém o estado atual de B. Comparação integral de dados selecionados/preservados, 498 FKs físicas e verificações suplementares. Banco de origem permanece intacto. Inconsistência suplementar deliberada é recusada e bancos temporários removidos.
- Triggers e modos originais são comparados entre origem/alvo e restaurados antes do commit. Os triggers globais sem escopo de Tenant e os internos/FKs não são suspensos. Eventos de plataforma com tenant_id seguem o mesmo filtro de linhas e digest de preservação dos demais registros tenant-scoped.

Comando do runner: imagem de ferramentas `sha256:af0d0d6e2d8f69ebeac03dc9c7c352cdd74a8dfc94d1bd88acde7e813fcbb8e9`, fonte atual montada read-only em `/code`, `PYTHONPATH=/code/backend:/code/scripts`, `PYTHONDONTWRITEBYTECODE=1`, executando `/code/scripts/prove_integrated_backup_media.py`. PostgreSQL exclusivo com `--network none`, sem portas ou volumes persistentes; runner compartilha apenas o loopback desse container. Root read-only, `/tmp` descartável com teto virtual de 16 GiB para respeitar o piso de espaço livre da engine; consumo da fixture é pequeno. O teto tmpfs não prova capacidade física do host de produção. Nenhuma imagem de produto/release foi reconstruída ou publicada.

## Correções reveladas pelo ensaio

1. `lsjson --stat` real informa exit 3 para arquivo ausente em crypt/local, inclusive com pai existente. Upload estabelece somente o pai privado validado; exit 3 não vira ausência diretamente: uma consulta com nome exato, profundidade um e saída limitada deve confirmar lista vazia. Erro, resposta contraditória ou par parcial falham fechado.
2. O identificador lógico completo no basename ultrapassava o limite físico após criptografia. O basename passa a ser o UUID do objeto; os quatro UUIDs anteriores permanecem no diretório e o recibo lógico completo continua no catálogo/sidecar. Provider externo não foi ativado: nenhuma migração ou renomeação remota.
3. FKs `RESTRICT` não são adiadas por PostgreSQL; a remoção no alvo isolado agora respeita filho→pai. Ciclo restritivo desconhecido é recusado.
4. Triggers append-only impediam a substituição do histórico mesmo no alvo descartável. Suspensão transacional limitada aos triggers DELETE enumerados e às tabelas tenant-scoped, sob envelope isolado/locks/inventários, com restauração exata e rollback. Não existe bypass no banco ativo.
5. A fixture de janela privada do scheduler precisava selecionar um binding explícito antes de esperar enqueue no limite temporal. O teste mantém sua expectativa de 30 dias; não mudou a regra do produto.
6. Harness: envelopes TOTP sintéticos válidos antes de carregar atores, uso do singleton já semeado, cache Restic no HOME descartável e volume de staging compatível com o piso da engine. Nenhuma configuração real alterada.

## Validação proporcional

- Adapter Rclone + recuperação seletiva após as correções: **32 passed, 1 skipped**. Regressões de primeiro diretório, consulta exata, resposta ambígua, basename, exclusão exata, ordem RESTRICT e trigger não revisado.
- Scheduler/worker/dispatcher/Drive/exclusão de Tenant/Mercado Pago: **107 passed, 4 skipped**, mais uma fixture de scheduler inicialmente falha. Após corrigir somente essa fixture, o módulo scheduler passou **8 passed, 3 skipped**; os outros resultados continuam válidos e não foram repetidos.
- Executor/billing combinados: **31 passed, 2 skipped**; isolamento/schema de binding/conversão e contratos sintéticos de sidecar também passaram nesta candidata. Resultados anteriores dos módulos não afetados foram reutilizados.
- Inventário/recuperação/cadeia de migration: **22 passed, 1 skipped** antes dos ajustes de alvo; recuperação seletiva afetada foi repetida no grupo de 32 e no PostgreSQL real acima. Contratos do operador de release: **87 passed**.
- Frontend Créditos/dashboard: **19 passed**, TypeScript/build Next.js 16.4.5 com 27 páginas; ESLint dirigido sem apontamentos. Nenhum arquivo frontend mudou após esses resultados.
- Ruff dos módulos/testes afetados, OpenSpec estrito das três changes e `git diff --check` passaram. Skips dependentes de fixtures PostgreSQL não equivalem a aprovação de todos os testes concorrentes; a prova integrada acima executou PostgreSQL real com escopo próprio.
- Gitleaks do diff staged passou sem achados após substituir duas chaves de idempotência artificiais por UUIDs gerados na fixture; o teste afetado foi repetido e passou. Não houve segredo real detectado ou alterado. Containers descartáveis próprios foram recolhidos; a consulta final pelo label exclusivo da prova não retornou recursos.

## Limites e próxima etapa

### Correção da CI da PR 473 — 01/12/2026

Run `46774852006`, SHA `ace7b1aa`, falhou em inventários/fixtures após a adição das tabelas. Os gates homolog-inventory-policy/gemma-runtime apenas propagaram a falha backend; não houve runtime Gemma executado. Corrigido: bindings e referências entram no conjunto compartilhado de histórico preservado, usado também pelo reset; catálogo SQLite cria suas duas dependências; teste do head espera 0133; teste histórico 0122 insere ciclo/objeto por tabelas refletidas, sem levar colunas atuais a um schema antigo ou alterar a revisão testada.

Validação focada: **54 passed, 25 skipped** no grupo local sem URL PostgreSQL (limpeza/reset/catálogo/monitor); **5 passed** em PostgreSQL para migration histórica, upgrades/downgrades de carteira e bloqueios de histórico; **1 passed** no novo cenário PostgreSQL de binding preservado, com bloqueio de inserção concorrente até rollback e ausência de acesso à mídia; **31 passed, 2 skipped** em reset/migrations de tenant com PostgreSQL exclusivo (237,55 s). Os dois skips são limites do host/fixtures, sem declarar aprovação Linux. Ruff e OpenSpec estrito passaram. Nenhum código de transporte, carteira ou frontend mudou nesta correção; os resultados integrados anteriores continuam válidos. A CI do novo SHA permanece necessária.

Fechamento: CI `46779931385` concluída com `success` no SHA `66f99c2dc279fbd3b193abf591ffecfe1c53fe62`, confirmada pela API do GitHub após aviso do proprietário. PR 473 com mergeStateStatus CLEAN; nenhum merge/deploy executado. Este registro posterior fica local para consolidação documental, sem novo push que substitua o SHA já validado.

Após autorização explícita do proprietário, PR 473 integrada em 01/12/2026 às 21h59 BRT, merge `fb404f891499a7689b61c1b2b26364e82c5407a8`. Head e CI foram revalidados antes do merge; main ainda era `1bf4bb49`. Branch e worktrees preservadas. CI de main aguardando primeira conferência após 20 minutos. Sem deploy, migration operacional ou conversão real do proprietário.

CI de main confirmada `success`: run `46783570600`, SHA `fb404f891499a7689b61c1b2b26364e82c5407a8`, todos os quatro grupos backend e gates agregados aprovados. Consultas após 20 minutos e mais cinco minutos. Integração local encerrada; próximo trabalho é preparar o marco 3 operacional conforme os limites abaixo. Registro de fechamento preservado localmente para consolidação posterior, sem novo push documental nem repetição da CI.

Marcos locais 1 e 2 implementados e demonstrados, sujeitos à revisão/CI da candidata conjunta. O fluxo HTTP foi exercitado sem navegador; não é prova visual, carga de JPEG pelo navegador nem reprodução de lotes de produção. A fixture usa bytes artificiais, sem fotos ou dados reais. A chave sintética fica separada do repositório Restic; recuperação/custódia off-host real não foi demonstrada por este ensaio.

Marco 3 permanece aberto: revisão da candidata, nova allowlist/recibo B1 para o SHA final, reconciliação com runtime/hotfixes efetivos, inventário/drenagem/adopção dos modelos, custódia independente, conta/raiz/OAuth e credenciais antigas Drive, ativação autorizada, migrations/deploy e conversão real da carteira. Nenhum desses gates foi marcado concluído por prova local. Nenhuma produção, segredo, .env, domínio ou recurso de outro projeto foi alterado. Changes de origem não estão integralmente encerradas nem arquivadas; suas pendências operacionais continuam explícitas.
