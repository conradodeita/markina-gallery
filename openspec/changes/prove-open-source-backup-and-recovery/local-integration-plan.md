# Continuidade local integrada — 01/12/2026

## Decisão do proprietário

Agrupar o trabalho em três marcos: (1) implementação local integrada, (2) ensaio completo com dois Tenants sintéticos, (3) preparação da operação real com custódia/configuração/aprovação. Reutilizar testes/evidências enquanto as premissas não mudarem, executar somente validação afetada durante implementação e CI ampla no candidato combinado. Não criar nova PR por ajuste interno nem exigir evidências de produção para encerrar implementação local. Isso não autoriza operações no servidor ou mistura de dados reais.

## Marco 1 — candidata local

Partir de main 1bf4bb49 e fechamento documental eb25a97e, preservando todas as branches/worktrees. Reutilizar o backup/recuperação seletiva integrados, os hotfixes e os modelos B1. Portar semanticamente a carteira finita de codex/owner-finite-credits (a0582467) e os arquivos implementados pelo Executor B em C:/codex-data/worktrees/rclone-media-archive-provider-proposal/Photo Delivery. Não copiar baselines inteiras. Resolver a migration de binding aditivamente após head atual, sem reescrever 0127 do backup nem executar no servidor.

Preservar contratos: owner concede a si com auditoria e consome como outro Tenant; pedidos antigos isentos conservam snapshot, novos pedidos finite cobram; sem conversão de carteira real ou débito retroativo. Rclone somente crypt→local sintético no ensaio, binding explícito e durável tenant-scoped, sem migração/fallback de objetos Drive. OAuth/root reais, retenção/revogação de credenciais e V1 sem prova permanecem indisponíveis e fora da ativação local. A integração não escolhe identidade OAuth nem autoriza backfill ou destino externo.

O critério local é executar o mesmo fluxo de catálogo/fila/cobrança com provider Rclone local, sem substituir a engine por oracle test-only. Integrar os bindings ao inventário de ownership/recuperação seletiva e refletir o novo schema nas provas locais afetadas. O executor operacional B1 continua bloqueado pelos gates de host; isso não bloqueia o fluxo local sintético. Não criar um falso adapter mutável para afirmar prontidão operacional.

## Marco 2 — ensaio integrado

Reusar os harnesses de PostgreSQL/Restic/Rclone existentes. Uma execução combinada deve comprovar backup cifrado/restauração global, recuperação seletiva A preservando B e arquivo/recuperação fria com débito após integridade, falha sem débito e bloqueio cross-tenant. Recursos descartáveis próprios, sem destinos/credenciais reais, sem tocar containers/volumes de terceiros. Rodar apenas após a implementação combinada; os resultados anteriores dos componentes são apoio, não resultado integrado.

## Marco 3 — operação real

Custódia, instalação/adopção de modelos, drenagem, publicação/migrations, conversão real do owner e ativação permanecem sujeitos a inventário e autorização próprios. O êxito local não fecha esses gates. Registro conciso nesta change e uma PR integrada; sincronização/arquivo de specs apenas após revisão humana.
