# Reconciliação proposta de paths B1 — 01/12/2026

Somente preparação documental. Não é allowlist operacional, aprovação de deploy ou manifesto de workflow. Não usar run sintético nem declarar fingerprint operacional aprovado. A lista vigente não foi ampliada.

Base: `ad2e7ec171657862b6293be5260c912c47a5c815`. Candidata: `fb404f891499a7689b61c1b2b26364e82c5407a8`, CI main `46783570600` success. Os blobs abaixo são extraídos do Git, sem usar conteúdo da árvore local suja.

| Path | Estado | Blob Git | Grupo | Cobertura atual |
|---|---|---|---|---|
| `.github/workflows/ci.yml` | M | `9c254aec5b554494203d0cacee0083d311a44d92` | workflow/imagem/operador | já listado |
| `.github/workflows/global-postgresql-backup-release.yml` | A | `5781945243c8df4a74b91fae17bea795330b11c5` | workflow/imagem/operador | já listado |
| `.github/workflows/production-app-compose-bridge-install.yml` | M | `119c6a447102d562392ba5e352a4ee9566b407e8` | workflow/imagem/operador | já listado |
| `.github/workflows/production-tenant-postgresql-recovery.yml` | A | `77c3a596407a919bc4b6987a5ebab5f7e47f54c1` | workflow/imagem/operador | já listado |
| `backend/Dockerfile` | M | `36b6523d995f582a9bae3b9629ad3714ca45b6c4` | workflow/imagem/operador | já listado |
| `backend/app/auth.py` | M | `bfc86fbff2943c4ddf3f89168112a4f3b717bb30` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup.py` | A | `6c5768f2e0a852ae3a6590510f63d63a16cfb5aa` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup_callback.py` | A | `54b1d11fb8944e6b3b375f84f7bbaedb5bb7f483` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup_dispatch.py` | A | `23bc76c3ed822683c9cfe0157c26f2dc0ad76c95` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup_operations.py` | A | `280209ad0ca8da3333b75e74d74f992f8b160574` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup_release_migration.py` | A | `995fa7b33db3576194a155afdf3af7ff17fccd3c` | runtime API/worker | já listado |
| `backend/app/global_postgresql_backup_scheduler.py` | A | `885231a088c1f7ba878b3b9ee235002d77f2b546` | runtime API/worker | já listado |
| `backend/app/global_postgresql_selective_receipt.py` | A | `80bfc89062807c77f235b8d60c531b20271e4574` | runtime API/worker | já listado |
| `backend/app/global_postgresql_tenant_recovery.py` | A | `aec257fac6853a589aa59901f1183023f6acaa11` | runtime API/worker | já listado |
| `backend/app/global_postgresql_tenant_recovery_inventory.py` | A | `6935704d1df4cb11ac5f0ebdc82d73b6803c4f18` | runtime API/worker | já listado |
| `backend/app/global_postgresql_tenant_recovery_run.py` | A | `1d04ba5e42595460500d8b4d92d00c71ff8a7c44` | runtime API/worker | já listado |
| `backend/app/homolog_cleanup.py` | M | `0225c8eadd352d152c40243ce49f220154f1f733` | runtime API/worker | já listado |
| `backend/app/main.py` | M | `27d887a00c9a1c79140b4b43dd8ef0cec46386a2` | runtime API/worker | já listado |
| `backend/app/media.py` | M | `e7a32fc2aa98344e84d2989ef29c50558fc0813b` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_billing.py` | M | `79eb7fdd2fe84fca07b4959f0416d5e7508d4e4e` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_executor.py` | M | `227badc8d862e1c517ee5ce307a8cd5d6e031f67` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_manifest.py` | M | `5874fee8015d0ec78008702104b4098b5aba8cd9` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_provider_bindings.py` | A | `6a88b213d71ec54b580e8482ffb0d900a6ed7957` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_scheduler.py` | M | `d081777f54204086acab0786d5b3004233912169` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/media_archive_worker.py` | M | `f3e1c17d70dab372bd4251abdc2973e47e104bc5` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/mercadopago_credit_purchases.py` | M | `a57019b6b6c52dd5635c4d73f783c9a7b5f7cb84` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/owner_wallet_conversion.py` | A | `7de75e025bf30d842116aaedaf2315e2078d69f9` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/ownership_schema.py` | M | `798ef29205dffefc78808b27d7fa6211b4b15654` | runtime API/worker | já listado |
| `backend/app/payment_availability.py` | M | `8324000841b3451120b89fe36b98967c5da4e314` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/photographer_credits.py` | M | `fbdedd878f3a3c5d6dd4afeaaa26df0e25673e25` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/photographer_onboarding.py` | M | `f4ecf1182790b1d82298cdd2d80dc9ca06736f53` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/platform_console.py` | M | `f2ede15df81eec86eafaaa353a6bd0f1c94a5844` | runtime API/worker | já listado |
| `backend/app/preview_adjustment/worker.py` | M | `2cec410f0ada0dc298a36d508c4c2dcf3a174a34` | runtime API/worker | já listado |
| `backend/app/rclone_media_archive_storage.py` | A | `8de0b0cfe982ceb42fdfcb2723ee09fa5f15e4da` | runtime API/worker | revisão de inclusão pendente |
| `backend/app/worker.py` | M | `0ceb123b2e767407425c1c828a2cfec40310fa47` | runtime API/worker | já listado |
| `backend/backup-tools.lock` | A | `dd83f72767b6e7c42111d53e74c162a974b9b525` | runtime API/worker | já listado |
| `backend/licenses/backup-tools/rclone-COPYING` | A | `bc452e334de4ddcbb4923a20de74dfc5f4f24e29` | runtime API/worker | já listado |
| `backend/licenses/backup-tools/restic-LICENSE` | A | `29b2ee55a92ff2c5516d7b916224c85fa7e9139a` | runtime API/worker | já listado |
| `backend/migrations/versions/20261127_0127_global_postgresql_backup_runs.py` | A | `627f08d7feaf5047f43bef8842ead6991c6539c8` | migration | já listado |
| `backend/migrations/versions/20261128_0128_global_postgresql_backup_retention_state.py` | A | `d94c5521f0ffc949f26e76cca4f2a4b414fad9e3` | migration | já listado |
| `backend/migrations/versions/20261128_0129_global_postgresql_backup_operations.py` | A | `382a964ff4e1a8aedca45549f7a4dd9c0171d7c2` | migration | já listado |
| `backend/migrations/versions/20261130_0130_global_postgresql_backup_workflow_link.py` | A | `9796aeccc5edc18eaf6748bd7d630be73c2e618a` | migration | já listado |
| `backend/migrations/versions/20261130_0131_global_postgresql_backup_restore_receipt.py` | A | `b17f4dc1ca99215f5e5b787432db6f3b1a137c54` | migration | já listado |
| `backend/migrations/versions/20261130_0132_global_postgresql_selective_binding.py` | A | `82f9252905f383605d7d05afd98bd4daf8b84998` | migration | já listado |
| `backend/migrations/versions/20261201_0133_media_archive_provider_binding.py` | A | `132b3eddf9786f2e057cd13afed03f3171b384bd` | migration | revisão de inclusão pendente |
| `backend/tests/fixtures/media_archive_rclone_sidecar/duplicate_key.json` | A | `10aac3057d1100786966a572cd01bc486912ddf4` | teste | revisão de inclusão pendente |
| `backend/tests/fixtures/media_archive_rclone_sidecar/truncated.json` | A | `5ad9a12eb7e40880731297f857db3a0716f8a541` | teste | revisão de inclusão pendente |
| `backend/tests/fixtures/media_archive_rclone_sidecar/valid_v1.json` | A | `1100c1e113814c070d7f35c53c87b61683f58a85` | teste | revisão de inclusão pendente |
| `backend/tests/test_backup_tools_packaging.py` | A | `90f02181df99e275959004fca1208b371e09ca30` | teste | já listado |
| `backend/tests/test_global_postgresql_backup.py` | A | `cd462076b52dd27b526d0234a9a17dcdc122df47` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_callback.py` | A | `0ab867d967aa23de661c595d7e73303b0d8969f1` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_dispatch.py` | A | `d49f6e8d1d2402bf606e263f3341167ee6079db7` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_operations.py` | A | `f07898165aafd8a38b45fb856d8920560c52f199` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_release_migration.py` | A | `3026649c99cfbaf0094330045fcc34a5df809060` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_restore.py` | A | `2e4b0908f0aee8a1b8eafdb894fdebadfc620600` | teste | já listado |
| `backend/tests/test_global_postgresql_backup_scheduler.py` | A | `a85acf92f20dff0d5ad350ff49ff5a5c6fe37de1` | teste | já listado |
| `backend/tests/test_global_postgresql_selective_receipt.py` | A | `32e6c12b1a60cd6b0188b3c7ec3ba1586fb3fe0d` | teste | já listado |
| `backend/tests/test_global_postgresql_tenant_recovery.py` | A | `7b337e23bab1b6112962e74b25fc2397b83f1e97` | teste | já listado |
| `backend/tests/test_global_postgresql_tenant_recovery_inventory.py` | A | `fc14f8540fd760f943121397fc4f42074ae63ed0` | teste | já listado |
| `backend/tests/test_global_postgresql_tenant_recovery_run.py` | A | `8bd04ba9319b389dd2a521438866e5b2e537b78c` | teste | já listado |
| `backend/tests/test_google_drive_media_archive_storage.py` | M | `638c1e02a4f5854b05c430afe2515ff1c47e1847` | teste | revisão de inclusão pendente |
| `backend/tests/test_homolog_cleanup.py` | M | `d6bd78a4bb91a580036a348ffc8375cdfe685b61` | teste | já listado |
| `backend/tests/test_homolog_cleanup_retained_history_postgres.py` | M | `32c5f4cec23996cb4047ae2671970235cd0eaade` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_billing.py` | M | `fa3e51ab2ee78b4a2672f3c23b69cfd2274f22fa` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_catalog.py` | M | `e9dd5231e51e9c38952e4f7482495c090b309a15` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_dispatcher.py` | M | `a0a75bb305b1d34c7efba6d2892e18dd72d73c37` | teste | já listado |
| `backend/tests/test_media_archive_executor.py` | M | `924d0b8e5dc9fe3bd5452bdc11994fbfa52954d0` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_provider_binding_migration.py` | A | `3628de0c522fcd1002df5fedea0bc3f2af4b61d2` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_provider_bindings.py` | A | `a511d2e9df8f079dc9f8199b244ca492c2fb3185` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_rclone_binding_contract.py` | A | `98deedca22b1046b512c65df85dcc86f2b9ef6fe` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_rclone_sidecar_contract.py` | A | `b33e6fa09eb51bf9c6bf9bdc31520db50ccc0a39` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_scheduler.py` | M | `862e2184c9cea13801b6dad73c7f4d82532938e9` | teste | revisão de inclusão pendente |
| `backend/tests/test_media_archive_worker.py` | M | `7f17886eedca394a588dcbced25536d31d086df5` | teste | revisão de inclusão pendente |
| `backend/tests/test_mercadopago_credit_purchases.py` | M | `33cb7d396d97b57b6fb38366d3cc75ff7a025f56` | teste | revisão de inclusão pendente |
| `backend/tests/test_owner_wallet_conversion.py` | A | `a1ded589ab734949fae4a51ec837be125a65d949` | teste | revisão de inclusão pendente |
| `backend/tests/test_payment_filter_methods.py` | A | `0305f20b9fa172776c78c387944e94ba7d8e76fe` | teste | revisão de inclusão pendente |
| `backend/tests/test_payment_status_visual_groups.py` | M | `be9b89d232c6873d37b6521bdeb9df1e0f6752d2` | teste | revisão de inclusão pendente |
| `backend/tests/test_photographer_credits.py` | M | `244d1640a7820f11abfc2b41f08a2aca4f155c6b` | teste | revisão de inclusão pendente |
| `backend/tests/test_platform_console.py` | M | `c38717a6e6e3082e5d7fd9eae54a7c546afc072c` | teste | já listado |
| `backend/tests/test_preview_adjustment_worker_shutdown.py` | A | `aad45d7dae6768cef935228e72d7b891a4f4bc1a` | teste | já listado |
| `backend/tests/test_rclone_media_archive_storage.py` | A | `1e471b868c43dac7698634b4ed8eb6ba87abd051` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_commerce.py` | M | `fc2e29feaadd8634f0d2bf89778705e3b6ab1e41` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_domain.py` | M | `a36d8e566c4a128a2c424d49aaf149fc799f0337` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_media_deletion.py` | M | `fa1b77406b7367e265e50a22002d459bd0354a5f` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_media_deletion_migration.py` | M | `40c0056653aaafe7939b85299437bb477d938197` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_media_jobs.py` | M | `f628e81ae5e31ced666242d00d1bb17cad190c0a` | teste | revisão de inclusão pendente |
| `backend/tests/test_tenant_migration.py` | M | `85187f89b51f962504dd034ac4050aadcd21f03b` | teste | já listado |
| `backend/tests/test_tenant_owner_reset.py` | M | `8be69b4663bc391a2268eb9c2186d314c888308a` | teste | já listado |
| `backend/tests/test_tenant_ownership_schema.py` | M | `32351b31b45e31ec7b94efa49c4934e10a25ad1e` | teste | já listado |
| `backend/tests/test_tenant_photographer_migration.py` | M | `0b4c437f69ccae8851437453c8db91ee95d82fb5` | teste | já listado |
| `backend/tests/test_upload_media_transaction.py` | A | `8ce87d48956e65ab17ff061c2078c3f6325cd2c4` | teste | revisão de inclusão pendente |
| `backend/tests/test_worker_global_backup_schedule.py` | A | `cbb24eb1f6cfdc08e7ba5f35e6a9ee69a73a5e8e` | teste | já listado |
| `backend/tests/test_worker_global_backup_schedule_runtime.py` | A | `ea2da86d6b9bfae9c2eb8f5b5391111b8a9224d9` | teste | já listado |
| `docker/docker-compose.yml` | M | `fe31659fc5668bd924b032e2cb6504eba022039c` | workflow/imagem/operador | já listado |
| `docs/RELEASE-DEPENDENCIES.md` | M | `6dd8480a893a0da18747f0ddf7f334de9a8e5245` | runtime API/worker | já listado |
| `frontend/app/admin/credits/credit-shortfall-notice.tsx` | M | `821b38a871059619895a2b867dbca0495b148564` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/credits/credit-upload-status.test.tsx` | M | `adb8a0367f14e51a87d3e7638f8e8651150d5813` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/credits/credit-upload-status.tsx` | M | `38aad589df4c36fc52da8fa7a5c1b26e99ae9fa1` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/credits/page.test.tsx` | M | `dcf0c92ef665227d17a286fcd2ac0ea8731170cb` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/credits/page.tsx` | M | `45693ff50bf7cd7a3354ad71fa58ced7e04fa0b5` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/galleries/folder-upload-progress.tsx` | M | `26c77d4cc3c0d2ff6eaf540fba631cfe87a5792e` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/galleries/gallery-editor.test.tsx` | M | `efa4c704d6caf44c46bbbd9ae0d772756703a31e` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.tsx` | M | `c9b39f898410420e973cf2879ed49b230a5bd563` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/page.test.tsx` | M | `52b8c143c667522cdad2bf36751d7c4086905788` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/page.tsx` | M | `7c1ef5b3d87d3db31b06304527bd9aa92e9c69a9` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/payments/page.tsx` | M | `306a0c82a60fc1665c715ab1565f0aa59cca0d64` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/payments/redesign.test.tsx` | M | `9ef9837a769d174d63343372445af0a4ea2c2d54` | interface W1 | revisão de inclusão pendente |
| `frontend/app/admin/platform/page.test.tsx` | M | `6d52609d77aa18ff4d8d0d6cfaa12a9bf9bf8e7b` | interface W1 | já listado |
| `frontend/app/admin/platform/page.tsx` | M | `ac03a92b99047df1d1ef77b2a4ea334072c4333d` | interface W1 | já listado |
| `frontend/app/admin/platform/platform-console.module.css` | A | `cf53d08ee3b46a78777bb2fa18eecd6345f0e8e7` | interface W1 | já listado |
| `frontend/app/library/mercadopago-product.test.tsx` | M | `886fc2f49c11fb78114bf5fab90c0e62dc2a4749` | interface W1 | revisão de inclusão pendente |
| `openspec/changes/add-open-source-global-postgresql-backup/.openspec.yaml` | A | `7ed429c59271022891e74ad32b8a3570fa51fa65` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/capacity-inventory-plan.md` | A | `b5077b508dedc4cfb6468a34ee46391de73e505c` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/design.md` | A | `402a38bbd262a55e0bcb48af88edd1600e83d4e3` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/drive-authorization-plan.md` | A | `942f7377ef60f69f04af76c140739f129ecc8bfc` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/handoff-bootstrap-review.md` | A | `d7da552b5c63ca18ed0c38bda75cdb7692200385` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/main-integration-review-20261201.md` | A | `e58b300d399909ee69daa379b90178721a9ce6c1` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/proposal.md` | A | `faf5250fb5e2a624fb2bca21194d1bf4677517e1` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/publication-scope-review.md` | A | `201e95b8b52f392dcc20e4aa08cc67559d012f69` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/selective-recovery-operational-preflight.md` | A | `6d22de048a654d8c3e43ab6b62a713a57983c0af` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/specs/deployment-operations/global-postgresql-backup/spec.md` | A | `56bc0cc3ed6350467c143830f2d2379ddfc339eb` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/specs/platform-admin/owner-console/spec.md` | A | `6df6a63461f46f77a4280bc27fb02ab52dadaf43` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/tasks.md` | A | `88d053fbbaa30ef3f2a2a3089a526ee5eeeba876` | evidência/spec | já listado |
| `openspec/changes/add-open-source-global-postgresql-backup/validation-results.md` | A | `d1fc9e8c87e408fda5ab7deb00af444a1554b426` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/.openspec.yaml` | A | `d24126c020d71bde36d89e622a43da808991f3da` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/compose-model-validation.md` | A | `3252770061f2c4e452ed6cdc51ec7c0fb555e890` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/add-protected-global-postgresql-backup-release/design.md` | A | `b072472b0b5d35906f89fa17690797cb439bdc07` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/host-model-proof-20261201.md` | A | `af5456f99bc1f34af0c0269b890f45e6ef955ce5` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/add-protected-global-postgresql-backup-release/model-adoption-local-validation.md` | A | `aa7e5bee29a9d31ade7de1c42e4fd327262a5903` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/add-protected-global-postgresql-backup-release/path-allowlists.md` | A | `315ef15696116de5705a2558984c3d2ad1641de6` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/proposal.md` | A | `58cce461fd9ee2194f8d4d68718d779a5e61663c` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/release-reconciliation-queue.md` | A | `65b42b3be9bd068067589d23009f54b72f0efa66` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/add-protected-global-postgresql-backup-release/specs/deployment-operations/spec.md` | A | `13f1884bb0672b98a54e565678a550617e4dea76` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/tasks.md` | A | `7b8c5af9c66a8d14bf872caec9b7ae04b82e1ec0` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/validation.md` | A | `8c47e2b27884d6782d52aa691261d01487642748` | evidência/spec | já listado |
| `openspec/changes/add-protected-global-postgresql-backup-release/writer-model-reconciliation-20261201.md` | A | `1bcc4164d7ebb196d85817729c1d346400d0a889` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/add-protected-global-postgresql-backup-release/writer-runtime-inventory-20261201.md` | A | `002498c8e71fa2caf1a93e2586217bd8504a8a2a` | evidência/spec | já listado |
| `openspec/changes/fix-production-sales-financial-filters/.openspec.yaml` | A | `785b150741e52e1a4e64caa341084998a650b089` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-sales-financial-filters/design.md` | A | `a11e03b63a7c65379614fee6d81e160cf3aceaf0` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-sales-financial-filters/proposal.md` | A | `78af16b2107b487f057172603ab48bf6488a12a9` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-sales-financial-filters/specs/gallery-sales/payment-operations-dashboard/spec.md` | A | `a5deaa913513b312f6be30f7e67aef0353218207` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-sales-financial-filters/tasks.md` | A | `fb653106d3fb9ca749105fd16ee3021624820de0` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-sales-financial-filters/validation.md` | A | `20f490326a87169ee2c2dfcce970de0ff60073eb` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/.openspec.yaml` | A | `4a154dfe7a97c21a1a34588885f7e4face208a5f` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/design.md` | A | `284595805a3501bd63b5351f83202e8d82919ee6` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/proposal.md` | A | `9c5e497e56ecbe8482b6c43570c76df453e0f796` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/billing/photographer-credit-wallet/spec.md` | A | `5218acb139b4e68b249d2165a7b7e35c2b59a466` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/deployment-operations/spec.md` | A | `96b943ac480a7973155829c8504b27139c8a8068` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/media-storage/protected-previews/spec.md` | A | `cda3ecf9d540df86b80987f4eea4dbf46d3d3753` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/tasks.md` | A | `d539a872386337a03f7f26ec73e8dbe32e15179a` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/fix-production-upload-worker-and-owner-feedback/validation.md` | A | `2a56d7466914eb0d31793785296cd469564621ae` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/.openspec.yaml` | A | `7ed429c59271022891e74ad32b8a3570fa51fa65` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/design.md` | A | `4f90d04d78af39fd40809384bc3ab307e8fd0e7a` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/proposal.md` | A | `03e8b40e5da507f60d85b2241733c651f51db14e` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/specs/media-storage/gallery-media-archive/spec.md` | A | `7ca7e4d223985b47455ba3d5d7f5dde2b44429f9` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/specs/media-storage/rclone-media-archive-storage/spec.md` | A | `63b1b8300bde2a2f9487106244b807b828ce7903` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/tasks.md` | A | `30b0c4576379fc68b4a0f511f385d805f99edea4` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/integrate-rclone-media-archive-storage/validation.md` | A | `531f22d66fb9ec390d6963275682662103aee55e` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/prove-open-source-backup-and-recovery/design.md` | M | `9fd554ff9b7a9503c195693134e84a954a22f135` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/prove-open-source-backup-and-recovery/local-integrated-validation.md` | A | `5ee950d577b79e44c85ac028fcb819cd73b0c76f` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/prove-open-source-backup-and-recovery/local-integration-plan.md` | A | `e7f476df7de3e9ab3f5b457c0af4ab6b77c56b78` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/prove-open-source-backup-and-recovery/specs/media-storage/open-source-backup-recovery-proof/spec.md` | M | `d794a8bd0b34f30776f490d79d28c5a3a53129b1` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/prove-open-source-backup-and-recovery/tasks.md` | M | `c567ec05c0cde3998c945ed1bb1adef00c0e7d62` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/.openspec.yaml` | A | `b4bbeb946f4c4d9310ee8730c5f89564bc95e9f0` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/design.md` | A | `3d8a6fb4d0a897ff48c874b8e2800f36940b00e7` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/proposal.md` | A | `9e927a7667b18d39db0ef0d6f4adb1c825229ace` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/specs/hotfix-reconciliation/spec.md` | A | `2f1fa2a3d44f7e5c980e5a02e3fb76d0072e2028` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/tasks.md` | A | `8dec50e510e11ad158b8f2f4f3eb288d4cdf1f7e` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/reconcile-production-hotfixes-into-saas/validation.md` | A | `a107aa4856b025a94b61cf1284f08c002984f3f9` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/conversion-preflight.md` | A | `2cb0fbf3e48dc4e347951fd302f366b032c97eda` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/design.md` | A | `e6a87a0b467818519b7f36bf6f0f0a5090b43600` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/inventory.md` | A | `378cc4650f67699d8b5bc23362919953eda64364` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/proposal.md` | A | `7ee158815ead3f679929358333a850121b0310d0` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/specs/billing/photographer-credit-wallet/spec.md` | A | `b323d3a5ae921bbe6a29b997770629dc4d546b81` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/specs/media-storage/media-archive/spec.md` | A | `57883e496c64b013d3acd444d4fbb21549bf56ff` | evidência/spec | revisão de inclusão pendente |
| `openspec/changes/use-finite-owner-credits/tasks.md` | A | `e405952404f2163dfad01727a1cddee4fb5ce367` | evidência/spec | revisão de inclusão pendente |
| `scripts/dependency_release.py` | M | `aa5b900137d15918f26dcf2185f474a19d6008c0` | workflow/imagem/operador | já listado |
| `scripts/deploy-prod-app-services.sh` | M | `d98518d238355be2db797b6bcb48ace20cad2699` | workflow/imagem/operador | já listado |
| `scripts/global_postgresql_backup_release.py` | A | `ec6f35f47d3f4b884a70f67abc530e43beecaf63` | workflow/imagem/operador | já listado |
| `scripts/global_postgresql_backup_runtime.py` | A | `13018763196ae720edd1ef9edaa64fcafe689181` | workflow/imagem/operador | já listado |
| `scripts/install-prod-app-compose-bridge.sh` | M | `bce07577bae0025fcf53529b829c72d0f1518c13` | workflow/imagem/operador | já listado |
| `scripts/inventory-dependency-runtimes.py` | M | `dd1b4e4e542c2f75bda3ee4ad3a04a9338a42c26` | workflow/imagem/operador | já listado |
| `scripts/production-preflight-ssh-wrapper.sh` | M | `7f4f3f104522f6b211de425468eda310ef1e0bb9` | workflow/imagem/operador | já listado |
| `scripts/production_app_compose_bridge.py` | M | `30e85a9d3f5c863d4aeac68e48624ebd1d663717` | workflow/imagem/operador | já listado |
| `scripts/production_app_preflight_support.py` | M | `711592a4cc118da01cd13dc5db22f56f879102dd` | workflow/imagem/operador | já listado |
| `scripts/prove_global_postgresql_backup.py` | A | `f79b5e1af883a71fe333bb63bda03651765e9b4b` | workflow/imagem/operador | já listado |
| `scripts/prove_global_postgresql_backup_retention.py` | A | `795e5460ee414957440eca7e2eba3f3098e9f976` | workflow/imagem/operador | já listado |
| `scripts/prove_global_postgresql_tenant_recovery.py` | A | `49c02090c024378a16403331789d37ee89dcadb1` | workflow/imagem/operador | já listado |
| `scripts/prove_integrated_backup_media.py` | A | `15a7dbaa3b45559d6af44ab439e390aa1e138524` | workflow/imagem/operador | revisão de inclusão pendente |
| `scripts/prove_rclone_media_archive_local_copy.py` | A | `ba07ebe43592e3a54bc39ab7f865d7705922d183` | workflow/imagem/operador | revisão de inclusão pendente |
| `scripts/reset_homolog_owner.py` | M | `e9a163a5fb983370398df099c95ca25781144941` | workflow/imagem/operador | já listado |
| `scripts/restore_global_postgresql_backup.py` | A | `54a78cfdaf9b186f911ff6ad07a2d2f4c9465679` | workflow/imagem/operador | já listado |
| `scripts/run-selective-postgresql-handoff.sh` | A | `7e18abd2884ef6c749ba8e4ffa5dfb4729dbbf70` | workflow/imagem/operador | já listado |
| `scripts/selective_postgresql_bundle.py` | A | `edbba5495909ab6626dacc86b7b1127ff70b5ea4` | workflow/imagem/operador | já listado |
| `scripts/selective_postgresql_handoff.py` | A | `3936f345d0a94cd6103da262b92fb7b0e0134a06` | workflow/imagem/operador | já listado |
| `scripts/selective_postgresql_host.py` | A | `8b778397cb8bc5158c391ae26a8475e65583efda` | workflow/imagem/operador | já listado |
| `scripts/selective_postgresql_isolator.py` | A | `d9b3a43757e0b3b3650ee4c0a03c5e3cac097913` | workflow/imagem/operador | já listado |
| `scripts/send_selective_postgresql_receipt.py` | A | `b5b59837301f0a64d86e26290733c79b67cf705a` | workflow/imagem/operador | já listado |
| `scripts/smoke_backup_worker_tools.sh` | A | `b4485a8da362913d045a3025da4acf7b7bfd57a1` | workflow/imagem/operador | já listado |
| `scripts/test_dependency_release.py` | M | `6b08c9a6c3162ff4ed4295aae44afcb8506bccb4` | teste | já listado |
| `scripts/test_global_postgresql_backup_adoption.py` | A | `343e54a9724667dad79c2b02ff2a8dd72b79d78d` | teste | revisão de inclusão pendente |
| `scripts/test_global_postgresql_backup_release.py` | A | `a5eecacaaffd8f80cab184cb7a3942155526cec0` | teste | já listado |
| `scripts/test_global_postgresql_backup_runtime.py` | A | `1be7df97fbdc63766764d415e8c60632222d1163` | teste | já listado |
| `scripts/test_production_app_preflight_support.py` | M | `8ffd6a60bbad0b0ab84fbfd6e70a915aba2d8d40` | teste | já listado |
| `scripts/test_production_app_preflight_support_workflow.py` | M | `77ecfc525a9b6ea81f79e69181327044c1f596ef` | teste | já listado |
| `scripts/test_production_release_workflow_policy.py` | M | `a027717e12ea69959dc29c7c6ab7cbfd7e6a6d27` | teste | já listado |
| `scripts/test_prove_global_postgresql_backup.py` | A | `11a32f981b7b169e858ba906dcbe5c13a34ea9c3` | teste | já listado |
| `scripts/test_python_security_release.py` | M | `bd8e3cec336a67cb8006a4e618d5a98acf02a609` | teste | já listado |
| `scripts/test_selective_postgresql_bundle.py` | A | `f12ca9c03225c5a9429782310cb6ac338e602373` | teste | já listado |
| `scripts/test_selective_postgresql_handoff.py` | A | `b2e25e0c6b43ea98c1719957eb79f1613f6acbf8` | teste | já listado |
| `scripts/test_selective_postgresql_host.py` | A | `5f680a1d8ebee658f65326238c49daea3823a31e` | teste | já listado |
| `scripts/test_selective_postgresql_isolator.py` | A | `a455ef7dd8a0753e10925e40b88647de50d6d099` | teste | já listado |
| `scripts/test_upload_lock_postgres.py` | A | `7fbe58efb660400c2e1c748af0804d0db7225fae` | teste | revisão de inclusão pendente |

## Implicações

213 paths no diff; 101 ainda fora da allowlist vigente. A lista mistura runtime compartilhado, W1, hotfixes, migrations e evidência: não adicioná-los em bloco para fazer o gate passar. Revisar o limite W1/B1 e os blobs de runtime compartilhados antes de atualizar o contrato executável. Código de API/web/worker deve continuar vindo do mesmo SHA; modelos efetivos por serviço e configuração protegida permanecem preservados. Não mudar a base para esconder alterações de produto ou assumir que a revisão antiga representa o runtime.

## Bloqueadores confirmados

- Diretório protegido `/etc/pyp-global-postgresql-backup/` ausente no servidor, verificado somente por metadados em 01/12/2026. Configuração de destino, senha/config Rclone e DSN não provisionados nesse local. Não procurar ou reutilizar credenciais de outras integrações.
- Custódia independente e recuperação das chaves ainda não comprovadas. Existência da pasta local de backups ou de credenciais OAuth de outro fluxo não satisfaz esse gate.
- Imagens de release B1, digests de artifact e run de release não existem para este pacote por esta preparação. Não inventar IDs de execução.
- Schema ativo 0126; cadeia explícita candidata 0127/0128/0129/0130/0131/0132/0133, validada localmente. Operação real requer compatibilidade dos consumidores, drenagem e autorização próprias.
- Instalação/adopção protegida dos modelos e fingerprint vinculado ao SHA final ainda pendentes. Inventário SSH atual é diagnóstico, não substitui o recibo protegido de release.

## Próxima execução

Fechar a revisão de escopo W1/B1 no contrato OpenSpec e produzir a alteração da allowlist exata com testes existentes; em paralelo lógico, preparar um plano explícito de provisionamento/custódia para aprovação humana antes de criar ou copiar material real. Não há autorização nesta etapa para OAuth, geração de credencial real, escrita no host, migration ou deploy.
