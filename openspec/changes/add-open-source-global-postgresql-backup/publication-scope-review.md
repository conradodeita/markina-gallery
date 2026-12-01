# Recorte para revisão de publicação da #443

## Estado

HEAD local/remoto observado em 30/11/2026: 9fda79da1f5ec718cad06c17a1836a64bce9587a. A PR permanece draft e atrás da main. Nenhum arquivo foi staged nesta preparação.

O recorte abaixo cobre o trabalho acumulado de backup/restauração do Executor A e a continuação seletiva desta coordenação. Parte do trabalho antecede esta sessão. AGENTS.md contém proteção expressa contra commit de arquivos preexistentes/alheios. A ordem expressa do proprietário nesta coordenação determina reaproveitar a implementação anterior e produzir entregas integradas. Essa autorização cobre os deltas relacionados à mesma change após revisão; alterações alheias permanecem excluídas. Esta lista não constitui aprovação nem declaração de validação de todos os caminhos.

## Validação reutilizável e checkpoint integrado

- Último checkpoint integrado: 164 testes backend passaram, dois skips e duas falhas de fixture por ausência do campo seletivo em recibos globais.
- As fixtures foram atualizadas sem mudar o código de execução. O módulo afetado passou 16 testes após a correção. Os demais resultados permanecem válidos no escopo inalterado.
- 30 testes dos novos scripts de host/handoff/pacote/isolador passaram no checkpoint anterior.
- Workflow de suporte e política de release passaram. A política confirma publicação API/web indisponível por arquivo fora do escopo.
- Nenhum novo commit/SHA de CI existe. UI, build e pacote final no SHA candidato ainda precisam do recorte de integração e das validações aplicáveis.

## Paths candidatos e fingerprints locais

O SHA-256 identifica bytes locais revisáveis e não conteúdo publicado nem histórico de proveniência. Antes de commit, revisar por hunk e excluir qualquer delta alheio. Arquivos de teste e evidência permanecem vinculados à implementação que protegem.

| Path | SHA-256 local |
| --- | --- |
| `.github/workflows/ci.yml` | `1b2ef658274ab8259ba622506a6497432de333e76fbdfab9fef7c94d8eb5677e` |
| `.github/workflows/production-app-compose-bridge-install.yml` | `5d41cf2dcd40a1f55ab258d59a7fcd3d1dfbea261fa2d0d35368b00d865543dc` |
| `backend/app/auth.py` | `4f1ca63e1f79c1e238e2b4f657acf420babdf5cfaa2286092cec61a4d3ec91db` |
| `backend/app/global_postgresql_backup.py` | `bb38164e9c65c94a2779c554a9b5486df88aa16f6c02d71cc164f05cf8266f52` |
| `backend/app/global_postgresql_backup_operations.py` | `0c3a8b3d8dd026a4d7434bc499dd1e0fd4d11da907c11acda124e0ff16a06f72` |
| `backend/app/global_postgresql_backup_scheduler.py` | `7f1039c02eb398a1059f76e90d476393677ebd48de77fb8ec26a2d6e75ac169d` |
| `backend/app/main.py` | `92bc11e38498ec94836b721e581a84d69d0eb1609e9ec1d11d6aea0f6327c139` |
| `backend/app/platform_console.py` | `505d838122fc1c8c3c83f66100321666d121c622927c939070d820fddfed01b5` |
| `backend/migrations/versions/20261127_0127_global_postgresql_backup_runs.py` | `0611a9e473f7eca697b8c932438f534154597448be7e22bff01d7664e1449068` |
| `backend/tests/test_global_postgresql_backup.py` | `017a16b4c229feff1164401944cecb913fabb5137faacc127f7af9be69e3d01c` |
| `backend/tests/test_global_postgresql_backup_operations.py` | `4b2305f787ee5709e3cb62f104607ece4455b632247fb76b245046858b0e3e51` |
| `backend/tests/test_global_postgresql_backup_restore.py` | `132749e2986766942d1e54194b873aa49408bb62e017c9a47f31b572647e635c` |
| `backend/tests/test_platform_console.py` | `3a5743c28177fff96276446703bdef4fd342d6fd890e3d745b39f6d2f029e51d` |
| `backend/tests/test_tenant_photographer_migration.py` | `d20dc19c919344d5e0a0db6a11e0450b17d678cd8d9526f84f1142bc5021e460` |
| `openspec/changes/add-open-source-global-postgresql-backup/capacity-inventory-plan.md` | `1e93c1763a7ba6c8e76163d873e87acb76340294ca9b82a858a779348e7ed544` |
| `openspec/changes/add-open-source-global-postgresql-backup/design.md` | `8e8dd220ad5e418eec5fc025b4b88276341a99e8de7a0f12b860d79a6a16be8e` |
| `openspec/changes/add-open-source-global-postgresql-backup/drive-authorization-plan.md` | `3a73ac6ebfede7f9d6430364aa4fb4dcf0bea3b6f956344773a7cd80a0aac5e8` |
| `openspec/changes/add-open-source-global-postgresql-backup/handoff-bootstrap-review.md` | `bbf8e9eeb66361a3b142fd1353355b9d751a793764b933511cbc60dcc518822f` |
| `openspec/changes/add-open-source-global-postgresql-backup/proposal.md` | `4f16b3e1f5e2364c5c96a7ffe9ece8730670ae920a648b4a23f22b7e66251bf1` |
| `openspec/changes/add-open-source-global-postgresql-backup/specs/deployment-operations/global-postgresql-backup/spec.md` | `8bc62c2937695097f8f2e1265c2a77229fbee025b7c1882e478a86e1842298e9` |
| `openspec/changes/add-open-source-global-postgresql-backup/specs/platform-admin/owner-console/spec.md` | `6ac7877e95a85342048528599925032e07b1392aed50a0ce61e4dea592267f71` |
| `openspec/changes/add-open-source-global-postgresql-backup/tasks.md` | `bd7fc90419aa2bf9c201fec31423dd3b8b7b9cdf49f561ce4ff346a876f709c4` |
| `openspec/changes/add-open-source-global-postgresql-backup/validation-results.md` | `4a4ef7a838f3a4e854c86ed0875aa0c15c7321cf74efb6acf41cce9d0f3802a0` |
| `scripts/install-prod-app-compose-bridge.sh` | `f56ffe524268f557a08859ea471a38a7ccfb442d6678122fc1924b891d886028` |
| `scripts/production_app_preflight_support.py` | `37182a06e5a8dd8d12a4ca229b01ef952d572b2396c63f8480bf261365e37906` |
| `scripts/prove_global_postgresql_backup.py` | `dcc483bac0fee84585a4bdb1656429ced1fde26b22e9643f4c05644ea9c13f67` |
| `scripts/restore_global_postgresql_backup.py` | `92292bee7af1b203c343453d881b3175a690f5f402c951107d92dad19b4e51e2` |
| `scripts/test_production_app_preflight_support.py` | `5b6f56a9c54e4db75049adeffc6cdef83d8a3d696d72b1f61dd0a2fdefd2ada7` |
| `scripts/test_production_app_preflight_support_workflow.py` | `f2b8a6189b74997142da25563fbfa0cad0fdfe5dc3e145616983a6c12878133e` |
| `scripts/test_production_release_workflow_policy.py` | `b7a773f7913876836814f1861e192aa6d2c3e5a8bb0c855fa9cdaaa77b902b44` |
| `scripts/test_prove_global_postgresql_backup.py` | `486b4efa37383c55e8da13f2d664754bd71205f825fcf44e64192110a016ae41` |
| `.github/workflows/production-tenant-postgresql-recovery.yml` | `1faefaf743995b2ac24889889d739628a0300c31245d09288b42959718c9c63e` |
| `backend/app/global_postgresql_backup_callback.py` | `15f2a183f6f3a8df66d9fe0c3c60594759d5d51a59d310e69b4985fda38df82e` |
| `backend/app/global_postgresql_backup_dispatch.py` | `81980551106d7476ae4e4ac7121e4f1f9d90dacfcecd7f980bf4f20f91282f90` |
| `backend/app/global_postgresql_selective_receipt.py` | `bf4b72481ec3c458157df231a5ea156ff7c966ce20b72dab0e69f4416defd907` |
| `backend/app/global_postgresql_tenant_recovery.py` | `9dd5eafb358782fa78d2da9e6d7ba9f0295a97d7f33cbff3274b3901e780abaa` |
| `backend/app/global_postgresql_tenant_recovery_inventory.py` | `ef32e3ee123601f0efb5af9e57240a585cfd789e02d27fdf8034c8e94b57afd7` |
| `backend/app/global_postgresql_tenant_recovery_run.py` | `2855f37e3d9964adf902e6cd55e5cd3b6fd78431429f1fcea4fdeb848da306fb` |
| `backend/migrations/versions/20261130_0130_global_postgresql_backup_workflow_link.py` | `63e8804af342a8d15ce9c6dff8e53f1b31c08301ca18c414d7374c890596ad09` |
| `backend/migrations/versions/20261130_0131_global_postgresql_backup_restore_receipt.py` | `3b34a8b21f40864ecbcd6d8fbc862f024855a92df8ca5c75189dfc1941dd347a` |
| `backend/migrations/versions/20261130_0132_global_postgresql_selective_binding.py` | `108667611183f15b24bec5fc031beed91f6a9a7a12bcd7453e9f6377f0240c85` |
| `backend/tests/test_global_postgresql_backup_callback.py` | `7c82e439c208573d38d0b9482e6e049a6b1a6b03d86d6b51b6524e193a407ac3` |
| `backend/tests/test_global_postgresql_backup_dispatch.py` | `b2cde6c9c61847e8cfa5f798a4e2df9a06fc721e20aa1ba4cc96885321bf6d39` |
| `backend/tests/test_global_postgresql_selective_receipt.py` | `c9ca4ab35eaa5bf22ec62b79e1e970c4a7de2cd348ab724e8368cf969aee6c7f` |
| `backend/tests/test_global_postgresql_tenant_recovery.py` | `7f4478594f3a2c82fc43be329167e955937cac2ab8d6d2f34e4ee3369504b970` |
| `backend/tests/test_global_postgresql_tenant_recovery_inventory.py` | `b4d7b6b3bff5b9439e94b60afc5c49a6800a696fea7342214f5a68cf7ba0335a` |
| `backend/tests/test_global_postgresql_tenant_recovery_run.py` | `f4654bd5d226d10034ea048a4ef955e66cb2dadd14d593982b4f40c3b7a79cee` |
| `openspec/changes/add-open-source-global-postgresql-backup/selective-recovery-operational-preflight.md` | `a400ecdfaaa123b497a24b091eca7b98d09e0b634d435c7cc5fe1a36f5a70ca4` |
| `scripts/prove_global_postgresql_tenant_recovery.py` | `abdbb2b99c7b26cdbdd932b4c209f7391e54bec7f5519ff23b201d71adf87981` |
| `scripts/run-selective-postgresql-handoff.sh` | `ed8480dbb245f731c894281a89a3402ef2d535d3c6e867c18f340b76b3066133` |
| `scripts/selective_postgresql_bundle.py` | `b41803c792e39b2f386a0848d03281b8a269a0c64df87170ef0ad415c2968ade` |
| `scripts/selective_postgresql_handoff.py` | `fce22b0e4e0b40b231f6f30d0317514eb73492f976b5a2224002f6da763ace50` |
| `scripts/selective_postgresql_host.py` | `ecf6f7de8558f49a0932560de97284f3bdb20193a7c868b6b6d4d5242d792395` |
| `scripts/selective_postgresql_isolator.py` | `75d29647ab61b38e62f48b2024c47e4e59c7c52e1bea5a30109983c116f7680b` |
| `scripts/send_selective_postgresql_receipt.py` | `4f19cf97021c003f03185d7c730c85f9202f98c072d567d4880186b6e385f3bb` |
| `scripts/test_selective_postgresql_bundle.py` | `0677be95282f5c45c94bf91cb08be67d7c14b499027c4ae55dbfb635a70f1a96` |
| `scripts/test_selective_postgresql_handoff.py` | `16cb262880dfa049fb8347d9c9536efcce29d4c0a8f982d793b8f0622ee9142a` |
| `scripts/test_selective_postgresql_host.py` | `2fc4652eb0dcbc60b5efd07dae236e5485e207aa2cc7be9d363bf613a2c1490c` |
| `scripts/test_selective_postgresql_isolator.py` | `7d968b33a2ac06a156c8da615c3bfb1ec6832ce1c493295a2edf6ca82e413336` |

## Frontend preservado fora deste recorte backend/infra

O frontend contém composição visual anterior com #458 e alterações do Console de backup. Está preservado integralmente. O recorte de backend/infra não afirma compatibilidade final desse frontend.

- `frontend/app/admin/admin-navigation.tsx`
- `frontend/app/admin/layout.tsx`
- `frontend/app/admin/platform/page.test.tsx`
- `frontend/app/admin/platform/page.tsx`
- `frontend/app/theme-control.tsx`
- `frontend/app/admin/layout.test.tsx`
- `frontend/app/admin/overview-assets/LICENSE-Material-Symbols.txt`
- `frontend/app/admin/overview-assets/OFL-Plus-Jakarta-Sans.txt`
- `frontend/app/admin/overview-assets/material-symbols.woff2`
- `frontend/app/admin/overview-assets/plus-jakarta-sans-latin.woff2`
- `frontend/app/admin/overview-icon.tsx`
- `frontend/app/admin/overview-shell.test.tsx`
- `frontend/app/admin/overview-shell.tsx`
- `frontend/app/admin/overview.module.css`

## Gates seguintes

Revisão final de hunks/segredos; commits estritamente relacionados; push da branch e CI; revisão/merge; imagens e migrations do mesmo candidato. Inventário, provisionamento e ensaio protegido mantêm suas autorizações próprias. A task 3.7c continua aberta.

## Checkpoint antes do commit

O recorte final foi conferido por paths e inclui somente backend, infraestrutura/scripts e artefatos da change de backup. O frontend continua fora do commit. Ruff automático do backend passou após ajustes de imports e remoção de dois noqa obsoletos. Os testes focados de migrations passaram 4 casos, com um skip PostgreSQL por DSN ausente nesse seletor. A prova PostgreSQL isolada já registrada continua sendo a evidência da cadeia real.

Gitleaks 8.24.3, ZIP oficial com SHA-256 conferido, examinou cópia dos paths selecionados fora do Git com redaction=100: exit 0 e zero achados. O primeiro scan incluiu um manifesto local de hashes e acusou um checksum nesse manifesto; o arquivo gerado foi retirado do recorte e o scan dos arquivos candidatos passou. Nenhuma exceção foi adicionada ao scanner. Evidência é do conteúdo local selecionado, não do histórico inteiro ou CI.
