# Validação local — candidata pós-B1

## Estado e limites

Implementação local sobre `6fbdc4a7` na PR draft #508. O CI #1687 desse SHA foi conferido como success; ele não cobre estes deltas posteriores. A candidata combina Monitor Stitch, filtro legado tenant-scoped e adaptador protegido 0133 → 0134. CI do novo SHA, aceite visual humano, inventário operacional e publicação permanecem pendentes. Nenhum workflow operacional foi despachado; nenhum suporte remoto, segredo, configuração ou banco real foi alterado.

## Componentes e caracterização

- `post_b1_ui_release.py` seleciona perfil fixo, schemas, hash de migration e origem B1 publicada. Lê o journal B1 root-owned sem modificá-lo; cruza seus serviços/bindings com o inventário atual. A autenticação remota também exige run/attempt/workflow/revisão e título contendo SHA/candidate/program exatos da B1.
- Extração restrita: `_prepare_publication_payload` compartilha validação pura de modelos/fontes; `_load_publication` compartilha cache privado, digests e reconstituição; `_validate_evidence` compartilha autenticação de provas. Atributos de classe selecionam schema, comando, prefixos e tipo exato nos adaptadores. Os defaults B1, caller histórico e três workflows históricos permanecem inalterados. `PublicationExecutor` recusa um programa do tipo pós-B1.
- O adaptador reutiliza `MaintenanceExecutor`, `HostDrain`, projeções Compose, lock real e journal. Namespace de publicação `post-b1-ui-`, containers `pyp-post-b1-`, labels `io.pickyourpic.post-b1`; preserva originais. Não há segunda engine, downgrade ou restore do banco ativo.
- `post_b1_ui_migration.py` verifica head único 0134, parent 0133 e conteúdo normalizado SHA-256 antes do acesso mutável. O upgrade nomeia exclusivamente 0134. Uma base já em 0134 sem journal próprio é recusada.
- A retomada implementada é restrita a `schema_expanded`, backup íntegro, oito fronteiras de journal, nenhum início de troca de serviço, schema/configuração/pausa e proveniência revalidados. Não repete backup/migration. Estado incerto ou falha de serviço é preservado e recusado; não há recuperação automática após troca parcial de serviços. A task 2.2 permanece aberta até reconciliar e validar o procedimento autorizado de recuperação desse caso antes de um GO operacional.
- Bundle reutiliza formato e verificador existentes, com allowlist exata própria `release-paths.json`, base B1 publicada e revisão de paths/blobs. Nenhuma allowlist histórica foi ampliada. Manifesto não autoriza operação.
- Workflows manuais distintos para bundle, compatibilidade e preflight/publicação; `preflight_only=true` por padrão, main/CI do SHA exato, tentativa 1, ambientes revisados e fingerprint obrigatório. O preflight não ganha autorização para `apply`, drenagem ou troca. Wrapper aceita somente seletor fechado; token permanece JSON privado em stdin, sem shell/argv.

## Evidência automatizada

- PostgreSQL 17.11 sintético, run local `22ffdcc9193f44a480fdfdb577ece88c`: comando protegido 0133 → 0134 real, paleta neutra dos registros existentes, recusa de repetição e probes com imagem local anterior do worker, 136 tabelas e três classes de claim vazio. Containers próprios efêmeros, rede isolada, sem portas/volumes persistentes, cleanup conferido. Logs fora do Git em `C:/codex-data/temp/pyp-backup-ui-preview-20261204/prove-post-b1-migration.log`. Essa imagem local **não é prova das três imagens retidas em produção**.
- Preservada a prova local de dois Tenants em 0134 `08b5f9c301b542c28eea603876dc311f`: restauração do alvo, estabilidade do outro Tenant, paletas e relações; 498 FKs e três referências suplementares. Seus inputs de schema/roundtrip não mudaram. Não é dispatch/callback operacional da task 3.7c.
- Contratos POSIX executados em container Linux descartável, filesystem do repositório somente leitura, network none e tmpfs: perfil fixo, origem publicada, preparação sem efeitos, backup antes da migration, publicação limitada, falhas, retomada/cache e canais históricos. Checkpoint combinado: **219 testes e 24 subtests aprovados**, incluindo o controlador de compatibilidade pós-B1, recursos próprios e falhas/cleanup, sem mudar os defaults do contrato B1.
- Um teste adicional do loader pinado passou: imports usam objetos do SHA selecionado, incluindo o adaptador real, e restauram os módulos do checkout após a operação. A fronteira remota/API é sintética.
- Manifestos com objetos Git reais em repositórios temporários sintéticos: **13 testes aprovados** de create/verify/review, exclusividade, base/blob/path/CI e allowlist inválida.
- Backend: **35 testes aprovados** no helper novo, helper B1 e filtros financeiros, com SQLite descartável em tmpfs. Avisos existentes de depreciação e DDL cíclico; nenhuma falha. Os oito testes financeiros do checkpoint anterior continuam válidos para seus contratos mais amplos.
- UI consolidada: **110 testes em nove módulos aprovados**, ESLint dirigido e build Next 16.4.5/TypeScript aprovados em cópia isolada no D:. Igualdade de **305 arquivos frontend** conferida; excluídos somente os arquivos gerados `next-env.d.ts` e instruções geradas de agente.
- `ci_local.py` teve seleção inspecionada e checks executados pelo mesmo runner; somente o prefixo do lint frontend foi direcionado à cópia idêntica no D: para reutilizar dependências. Contratos rápidos, Ruff, lint integral frontend (zero erros, 33 avisos) e validações OpenSpec afetadas passaram. Validação OpenSpec integral: **219 itens aprovados**.

## Conferência funcional da prévia

Browser automatizado voltou a funcionar neste chat. Monitor foi observado em desktop e 390 px, menu responsivo e modo escuro; sem overflow horizontal. Aparência mostrou dez radios, seleção Oceano/salvar e seleção preservada após reload na fixture. Vendas sem histórico próprio não mostrou InfinitePay. Console mostrou os cards e ledger manual existentes, sem formulário de recuperação lógica por Tenant.

Em Créditos: processamento com 2/4 arquivos, 95 disponíveis/5 reservados; sucesso com reserva zero e ledger −5; falha com 100/zero e sem lançamento; incerteza com 95/5 e bloqueio de pedido duplicado. Essas transições são fixtures selecionadas manualmente, sem worker ou operação real. A fixture foi corrigida para não somar a taxa de recuperação ao indicador de consumo de JPEGs: o backend filtra `upload_consumption`, portanto aquela soma sintética era incorreta.

Índice local: `http://127.0.0.1:3147/`. Páginas: `http://127.0.0.1:3148/admin`, `/admin/system-monitor`, `/admin/platform`, `/admin/credits` e `/admin/payments`. Faixa explícita de fixtures em todas. O aceite humano solicitado pelo proprietário continua aberto; teste automatizado e HTTP 200 não o substituem.

## Gates independentes preservados

- Restore global run 46916820161 continua evidência válida do seu schema 0126 e cleanup; não satisfaz automaticamente o novo gate de restore compatível 0133. O novo caller exige recibo completo e job protegido correspondente. A origem/snapshot/run elegível ainda precisa ser preparada e aprovada.
- Task 3.7c: backend/launcher/workflow/callback existem; não há formulário na UI. Permanecem pendentes origem/snapshot compatíveis, DSN de ledger, App/secret mount autorizados, dispatch real, isolamento do alvo descartável, estabilidade do outro Tenant, callback e cleanup no caminho aprovado.
- Arquivo frio: pasta/ciclo inteiro por 30 dias e progresso por arquivo; nenhuma seleção de arquivo isolado. Reserva e débito após sucesso verificado são contratos implementados, mas os cenários desta prévia não comprovam a operação completa real.
- Carteira finita do proprietário tem código e concessão própria explícita. Conversão operacional e abertura histórica +N/−N ainda não executadas; abertura histórica requer change própria antes de implementação. Nenhuma reposição automática ou contabilização retroativa foi inventada.
- Scheduler/destino/dispatch, credenciais e novos deploys mantêm gates próprios. Os três arquivos locais de fechamento B1 permanecem fora dos commits desta candidata, com hashes preservados.
