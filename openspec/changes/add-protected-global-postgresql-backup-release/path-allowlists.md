# Allowlist candidata dos bundles de release

Revisão de 29/11/2026. Este artefato fixa paths por referência e SHA de origem; não autoriza merge, deploy, migration, uso de credenciais ou execução de CI. A allowlist tem validade somente para os SHAs abaixo. Qualquer atualização de branch exige recalcular e revisar os paths e blobs antes da task 1.3.

## Origem e base observadas

| Unidade/entrada | Ref | Base (merge-base com origin/main) | SHA de origem | Paths |
|---|---|---|---|---:|
| W1: #458 Stitch | `origin/codex/stitch-photographer-overview` | `ad2e7ec171657862b6293be5260c912c47a5c815` | `56488485a4ccf8f8d24eed50ce934a7fab147fc4` | 113 |
| W1: #460 Termos | `origin/codex/terms-before-upload-guidance` | `ad2e7ec171657862b6293be5260c912c47a5c815` | `4d9f410469b36d025c65f4dc7483718078e9fbb0` | 14 |
| W1: carteira finita do proprietário | `origin/codex/owner-finite-credits` | `ad2e7ec171657862b6293be5260c912c47a5c815` | `a0582467ab7ab150344fc80d2823dc64fec3ec1a` | 19 |
| B1: #443 backup global | `main coordenada + controles B1` | `ad2e7ec171657862b6293be5260c912c47a5c815` | `f4e6859f1c9cdfd0fb59af250b15470f03a30f39` | 250 |

`origin/main` foi consultada remotamente em 29/11/2026 e respondeu `ad2e7ec171657862b6293be5260c912c47a5c815`. Os três insumos W1 usam essa mesma base; B1 #443 usa a merge-base anterior `f3a7f04f8b5f992ddc57d25027788326f3bcf89b`. As referências remotas foram revalidadas com `git ls-remote`. Os PRs #443, #458 e #460 estavam Draft na consulta pública de 29/11; os checks de CI não foram consultados nesta revisão. A ref da carteira finita foi observada localmente/remotamente, mas nenhum PR correspondente foi confirmado nesta revisão.

A diferença de base não exige rebase para enumerar paths: cada lista abaixo pertence à sua própria base e SHA. A integração futura SHALL partir do SHA `main` então revisado e SHALL recalcular/validar paths e blobs contra o candidato final antes de formar bundle. Não atualizar branches automaticamente.

## Snapshot somente-leitura da produção — 29/11/2026

- API: container `markina-gallery-api-1` saudável, ativo há 2 dias; revision label `7dcd9ee809a1b506d30e3352f56f4ecc399ff886`; image ID `sha256:c0aed86f943e63f51b832c063f25e418e2537bab6ee3546656f5c0b56ef6df4a`.
- Web: container `markina-gallery-web-1` saudável, ativo há 2 dias; revision label `bfe511f850224823254b0fc9f51fa7ff60ecfba0`; image ID `sha256:d9dfa2dae3692688c93eebcb9daf9f988a48c9e4aa41ec391b276244ef88f7c6`.
- `markina-gallery-worker-1` e `markina-gallery-db-1` estavam saudáveis; o banco usava `postgres:17-alpine`. Não consultei schema, conteúdo, variáveis de ambiente ou arquivos de configuração.
- As duas revisions da API/web existem no clone local e são ancestrais do `origin/main` remoto `ad2e7ec1`. Portanto, as imagens em produção pertencem a código anterior ao candidato atual; não são prova de release do W1/B1.
- Evidência coletada por `docker ps` e `docker inspect` somente-leitura via SSH. Nenhum workflow/CI foi iniciado, nenhuma migration ou escrita operacional foi executada, e nenhum estado foi alterado.

## W1 — API/web de tenants

União deduplicada de #458, #460 e carteira finita: 141 paths. Excluem-se os dois paths compartilhados atribuídos exclusivamente a B1; ficam 139 paths.

- `backend/app/media_archive_billing.py`
- `backend/app/mercadopago_credit_purchases.py`
- `backend/app/owner_wallet_conversion.py`
- `backend/tests/test_media_archive_billing.py`
- `backend/tests/test_mercadopago_credit_purchases.py`
- `backend/tests/test_owner_wallet_conversion.py`
- `backend/tests/test_photographer_credits.py`
- `frontend/app/(public)/admin/account-action.tsx`
- `frontend/app/admin/admin-navigation.test.tsx`
- `frontend/app/admin/admin-navigation.tsx`
- `frontend/app/admin/catalog.module.css`
- `frontend/app/admin/clients/client-controls.tsx`
- `frontend/app/admin/clients/client-directory.test.tsx`
- `frontend/app/admin/clients/client-directory.tsx`
- `frontend/app/admin/credits/credit-shortfall-notice.tsx`
- `frontend/app/admin/credits/credits.module.css`
- `frontend/app/admin/credits/owner-credit-operations.module.css`
- `frontend/app/admin/credits/owner-credit-operations.tsx`
- `frontend/app/admin/credits/owner-media-archive-recoveries.module.css`
- `frontend/app/admin/credits/owner-media-archive-recoveries.tsx`
- `frontend/app/admin/credits/page.test.tsx`
- `frontend/app/admin/credits/page.tsx`
- `frontend/app/admin/galleries/[galleryId]/orders/gallery-orders.module.css`
- `frontend/app/admin/galleries/[galleryId]/orders/orders.test.tsx`
- `frontend/app/admin/galleries/[galleryId]/orders/page.tsx`
- `frontend/app/admin/galleries/[galleryId]/page.tsx`
- `frontend/app/admin/galleries/[galleryId]/pricing/page.tsx`
- `frontend/app/admin/galleries/[galleryId]/private-gallery.module.css`
- `frontend/app/admin/galleries/galleries.test.tsx`
- `frontend/app/admin/galleries/gallery-editor.test.tsx`
- `frontend/app/admin/galleries/new/new-gallery.module.css`
- `frontend/app/admin/galleries/new/page.test.tsx`
- `frontend/app/admin/galleries/new/page.tsx`
- `frontend/app/admin/galleries/page.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.upload-terms.test.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-settings-step.module.css`
- `frontend/app/admin/galleries/sources/[sourceId]/page.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/preview/page.test.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/preview/page.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/preview/preview.module.css`
- `frontend/app/admin/galleries/sources/[sourceId]/source-summary.module.css`
- `frontend/app/admin/layout.test.tsx`
- `frontend/app/admin/layout.tsx`
- `frontend/app/admin/notifications/notifications.module.css`
- `frontend/app/admin/notifications/page.test.tsx`
- `frontend/app/admin/notifications/page.tsx`
- `frontend/app/admin/overview-assets/LICENSE-Material-Symbols.txt`
- `frontend/app/admin/overview-assets/material-symbols.woff2`
- `frontend/app/admin/overview-assets/OFL-Plus-Jakarta-Sans.txt`
- `frontend/app/admin/overview-assets/plus-jakarta-sans-latin.woff2`
- `frontend/app/admin/overview-icon.tsx`
- `frontend/app/admin/overview-shell.test.tsx`
- `frontend/app/admin/overview-shell.tsx`
- `frontend/app/admin/overview.module.css`
- `frontend/app/admin/page.test.tsx`
- `frontend/app/admin/page.tsx`
- `frontend/app/admin/payments/page.test.tsx`
- `frontend/app/admin/payments/page.tsx`
- `frontend/app/admin/payments/payments.module.css`
- `frontend/app/admin/photographer-shell-routes.ts`
- `frontend/app/admin/photographer-upload-terms-dialog.module.css`
- `frontend/app/admin/photographer-upload-terms-dialog.test.tsx`
- `frontend/app/admin/photographer-upload-terms-dialog.tsx`
- `frontend/app/admin/platform/console-link.tsx`
- `frontend/app/admin/platform/google-drive-connect.tsx`
- `frontend/app/admin/platform/photographer-access-recovery.module.css`
- `frontend/app/admin/platform/photographer-access-recovery.tsx`
- `frontend/app/admin/platform/photographer-terms-editor.tsx`
- `frontend/app/admin/platform/photographer-terms-history.tsx`
- `frontend/app/admin/platform/photographer-totp-support.tsx`
- `frontend/app/admin/platform/tenant-closure-console.module.css`
- `frontend/app/admin/platform/tenant-closure-console.test.tsx`
- `frontend/app/admin/platform/tenant-closure-console.tsx`
- `frontend/app/admin/previews/page.tsx`
- `frontend/app/admin/previews/previews.module.css`
- `frontend/app/admin/pricing/page.tsx`
- `frontend/app/admin/pricing/pricing.module.css`
- `frontend/app/admin/settings/page.test.tsx`
- `frontend/app/admin/settings/page.tsx`
- `frontend/app/admin/settings/settings-page.module.css`
- `frontend/app/admin/system-monitor/monitor-link.tsx`
- `frontend/app/appearance-toolbar.tsx`
- `frontend/app/appearance.css`
- `frontend/app/auth-entry.module.css`
- `frontend/app/auth-entry.test.tsx`
- `frontend/app/auth-entry.tsx`
- `frontend/app/gallery-presentation.test.tsx`
- `frontend/app/gallery-presentation.tsx`
- `frontend/app/globals.css`
- `frontend/app/layout-system.test.ts`
- `frontend/app/layout.tsx`
- `frontend/app/library/cart/cart.module.css`
- `frontend/app/library/cart/cart.test.tsx`
- `frontend/app/library/cart/page.tsx`
- `frontend/app/library/library.module.css`
- `frontend/app/library/library.test.tsx`
- `frontend/app/library/page.tsx`
- `frontend/app/library/purchases/page.tsx`
- `frontend/app/library/purchases/purchases.module.css`
- `frontend/app/protected-photo-viewer.tsx`
- `frontend/app/public-galleries/[galleryId]/gallery.module.css`
- `frontend/app/public-galleries/[galleryId]/page.tsx`
- `frontend/app/public-galleries/public-gallery.test.tsx`
- `frontend/app/pwa-contract.test.ts`
- `frontend/app/theme-control.tsx`
- `frontend/app/ui-kit.tsx`
- `frontend/app/upload-jpeg.test.ts`
- `frontend/app/upload-jpeg.ts`
- `frontend/app/visual-hierarchy.css`
- `frontend/public/login-editorial.webp`
- `openspec/changes/refresh-owner-credit-operations/design.md`
- `openspec/changes/refresh-owner-credit-operations/proposal.md`
- `openspec/changes/refresh-owner-credit-operations/specs/platform-admin/owner-console/spec.md`
- `openspec/changes/refresh-owner-credit-operations/tasks.md`
- `openspec/changes/refresh-photographer-overview/.openspec.yaml`
- `openspec/changes/refresh-photographer-overview/design.md`
- `openspec/changes/refresh-photographer-overview/proposal.md`
- `openspec/changes/refresh-photographer-overview/specs/auth/spec.md`
- `openspec/changes/refresh-photographer-overview/specs/gallery-sales/operational-gallery-interface/spec.md`
- `openspec/changes/refresh-photographer-overview/specs/gallery-sales/original-gallery-experience/spec.md`
- `openspec/changes/refresh-photographer-overview/tasks.md`
- `openspec/changes/refresh-platform-owner-console/design.md`
- `openspec/changes/refresh-platform-owner-console/proposal.md`
- `openspec/changes/refresh-platform-owner-console/specs/platform-admin/owner-console/spec.md`
- `openspec/changes/refresh-platform-owner-console/tasks.md`
- `openspec/changes/show-terms-before-photographer-upload/.openspec.yaml`
- `openspec/changes/show-terms-before-photographer-upload/design.md`
- `openspec/changes/show-terms-before-photographer-upload/proposal.md`
- `openspec/changes/show-terms-before-photographer-upload/specs/billing/mercadopago-credit-purchases/spec.md`
- `openspec/changes/show-terms-before-photographer-upload/specs/photographer-onboarding/spec.md`
- `openspec/changes/show-terms-before-photographer-upload/tasks.md`
- `openspec/changes/use-finite-owner-credits/conversion-preflight.md`
- `openspec/changes/use-finite-owner-credits/design.md`
- `openspec/changes/use-finite-owner-credits/inventory.md`
- `openspec/changes/use-finite-owner-credits/proposal.md`
- `openspec/changes/use-finite-owner-credits/specs/billing/photographer-credit-wallet/spec.md`
- `openspec/changes/use-finite-owner-credits/specs/media-storage/media-archive/spec.md`
- `openspec/changes/use-finite-owner-credits/tasks.md`

## B1 — backup global

- `backend/requirements.txt`

- `scripts/test_third_party_report.py`

- `openspec/changes/add-protected-global-postgresql-backup-release/engine-unset-validation.md`

Transição coordenada autorizada em 01/12/2026. Fonte de produto: main fb404f891499a7689b61c1b2b26364e82c5407a8, CI 46783570600 success; o novo SHA de contrato deverá receber CI própria. Base preservada ad2e7ec171657862b6293be5260c912c47a5c815. Inclui hotfixes, carteira finita, arquivo frio e controles B1; não amplia o gate API/web. Blobs do candidato final são fixados pelo manifesto existente; esta lista não é autorização operacional. Referências W1 e snapshots anteriores abaixo são históricos.

Reconciliação em02/12/2026 contra candidato54eb3477:235paths desde a mesma base,19adições de controle já implementadas nas tasks13–20. Modelos privados instalados, observação, coordenadores, preparação/aplicação/reversão Nginx, drenagem e seus testes/plano estão enumerados abaixo por path exato; nenhum prefixo genérico foi autorizado. PR484/485 ainda exigem seus gates finais/integração; essa enumeração não alega CI verde desses SHAs ou autoriza operação. O manifesto final deve ser recalculado no SHA efetivamente integrado, sem renovar a base para esconder alterações. Ferramentas/credenciais/arquivos privados do host e artefatos de temp permanecem fora do pacote fonte.

Complemento da task21 no candidato2c546308: mais2paths exatos do preparador puro de modelos candidatos e regressões, total237desde a mesma base. Esse preparador preserva configuração, vincula imagens ao bundle e não publica serviços nem comprova compatibilidade de schema. A candidata completa ainda exige CI/manifesto/bundle/inventário/aprovação próprios.

Complemento local22 no candidatoa62059e9: mais3paths exatos para programa privado, executor e seus contratos; total240desde ad2e7ec1. Manutenção/drenagem e modelos21 receberam apenas os reforços necessários a esse programa. O teste de release recebeu IDs curtos para o payload oversized, sem alterar seu limite/contrato. Essa enumeração não autentica evidências ou autoriza janela no host; recalcular manifesto e vincular CI/bundle/inventário no SHA integrado final.

- `.github/workflows/ci.yml`
- `.github/workflows/global-postgresql-backup-release.yml`
- `.github/workflows/production-app-compose-bridge-install.yml`
- `.github/workflows/production-tenant-postgresql-recovery.yml`
- `backend/Dockerfile`
- `backend/app/auth.py`
- `backend/app/global_postgresql_backup.py`
- `backend/app/global_postgresql_backup_callback.py`
- `backend/app/global_postgresql_backup_dispatch.py`
- `backend/app/global_postgresql_backup_operations.py`
- `backend/app/global_postgresql_backup_release_migration.py`
- `backend/app/global_postgresql_backup_scheduler.py`
- `backend/app/global_postgresql_selective_receipt.py`
- `backend/app/global_postgresql_tenant_recovery.py`
- `backend/app/global_postgresql_tenant_recovery_inventory.py`
- `backend/app/global_postgresql_tenant_recovery_run.py`
- `backend/app/homolog_cleanup.py`
- `backend/app/main.py`
- `backend/app/media.py`
- `backend/app/media_archive_billing.py`
- `backend/app/media_archive_executor.py`
- `backend/app/media_archive_manifest.py`
- `backend/app/media_archive_provider_bindings.py`
- `backend/app/media_archive_scheduler.py`
- `backend/app/media_archive_worker.py`
- `backend/app/mercadopago_credit_purchases.py`
- `backend/app/owner_wallet_conversion.py`
- `backend/app/ownership_schema.py`
- `backend/app/payment_availability.py`
- `backend/app/photographer_credits.py`
- `backend/app/photographer_onboarding.py`
- `backend/app/platform_console.py`
- `backend/app/preview_adjustment/worker.py`
- `backend/app/rclone_media_archive_storage.py`
- `backend/app/worker.py`
- `backend/backup-tools.lock`
- `backend/licenses/backup-tools/rclone-COPYING`
- `backend/licenses/backup-tools/restic-LICENSE`
- `backend/migrations/versions/20261127_0127_global_postgresql_backup_runs.py`
- `backend/migrations/versions/20261128_0128_global_postgresql_backup_retention_state.py`
- `backend/migrations/versions/20261128_0129_global_postgresql_backup_operations.py`
- `backend/migrations/versions/20261130_0130_global_postgresql_backup_workflow_link.py`
- `backend/migrations/versions/20261130_0131_global_postgresql_backup_restore_receipt.py`
- `backend/migrations/versions/20261130_0132_global_postgresql_selective_binding.py`
- `backend/migrations/versions/20261201_0133_media_archive_provider_binding.py`
- `backend/tests/fixtures/media_archive_rclone_sidecar/duplicate_key.json`
- `backend/tests/fixtures/media_archive_rclone_sidecar/truncated.json`
- `backend/tests/fixtures/media_archive_rclone_sidecar/valid_v1.json`
- `backend/tests/test_backup_tools_packaging.py`
- `backend/tests/test_global_postgresql_backup.py`
- `backend/tests/test_global_postgresql_backup_callback.py`
- `backend/tests/test_global_postgresql_backup_dispatch.py`
- `backend/tests/test_global_postgresql_backup_operations.py`
- `backend/tests/test_global_postgresql_backup_release_migration.py`
- `backend/tests/test_global_postgresql_backup_restore.py`
- `backend/tests/test_global_postgresql_backup_scheduler.py`
- `backend/tests/test_global_postgresql_selective_receipt.py`
- `backend/tests/test_global_postgresql_tenant_recovery.py`
- `backend/tests/test_global_postgresql_tenant_recovery_inventory.py`
- `backend/tests/test_global_postgresql_tenant_recovery_run.py`
- `backend/tests/test_google_drive_media_archive_storage.py`
- `backend/tests/test_homolog_cleanup.py`
- `backend/tests/test_homolog_cleanup_retained_history_postgres.py`
- `backend/tests/test_media_archive_billing.py`
- `backend/tests/test_media_archive_catalog.py`
- `backend/tests/test_media_archive_dispatcher.py`
- `backend/tests/test_media_archive_executor.py`
- `backend/tests/test_media_archive_provider_binding_migration.py`
- `backend/tests/test_media_archive_provider_bindings.py`
- `backend/tests/test_media_archive_rclone_binding_contract.py`
- `backend/tests/test_media_archive_rclone_sidecar_contract.py`
- `backend/tests/test_media_archive_scheduler.py`
- `backend/tests/test_media_archive_worker.py`
- `backend/tests/test_mercadopago_credit_purchases.py`
- `backend/tests/test_owner_wallet_conversion.py`
- `backend/tests/test_payment_filter_methods.py`
- `backend/tests/test_payment_status_visual_groups.py`
- `backend/tests/test_photographer_credits.py`
- `backend/tests/test_platform_console.py`
- `backend/tests/test_preview_adjustment_worker_shutdown.py`
- `backend/tests/test_rclone_media_archive_storage.py`
- `backend/tests/test_tenant_commerce.py`
- `backend/tests/test_tenant_domain.py`
- `backend/tests/test_tenant_media_deletion.py`
- `backend/tests/test_tenant_media_deletion_migration.py`
- `backend/tests/test_tenant_media_jobs.py`
- `backend/tests/test_tenant_migration.py`
- `backend/tests/test_tenant_owner_reset.py`
- `backend/tests/test_tenant_ownership_schema.py`
- `backend/tests/test_tenant_photographer_migration.py`
- `backend/tests/test_upload_media_transaction.py`
- `backend/tests/test_worker_global_backup_schedule.py`
- `backend/tests/test_worker_global_backup_schedule_runtime.py`
- `docker/docker-compose.yml`
- `docs/RELEASE-DEPENDENCIES.md`
- `frontend/app/admin/credits/credit-shortfall-notice.tsx`
- `frontend/app/admin/credits/credit-upload-status.test.tsx`
- `frontend/app/admin/credits/credit-upload-status.tsx`
- `frontend/app/admin/credits/page.test.tsx`
- `frontend/app/admin/credits/page.tsx`
- `frontend/app/admin/galleries/folder-upload-progress.tsx`
- `frontend/app/admin/galleries/gallery-editor.test.tsx`
- `frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.tsx`
- `frontend/app/admin/page.test.tsx`
- `frontend/app/admin/page.tsx`
- `frontend/app/admin/payments/page.tsx`
- `frontend/app/admin/payments/redesign.test.tsx`
- `frontend/app/admin/platform/page.test.tsx`
- `frontend/app/admin/platform/page.tsx`
- `frontend/app/admin/platform/platform-console.module.css`
- `frontend/app/library/mercadopago-product.test.tsx`
- `openspec/changes/add-open-source-global-postgresql-backup/.openspec.yaml`
- `openspec/changes/add-open-source-global-postgresql-backup/capacity-inventory-plan.md`
- `openspec/changes/add-open-source-global-postgresql-backup/design.md`
- `openspec/changes/add-open-source-global-postgresql-backup/drive-authorization-plan.md`
- `openspec/changes/add-open-source-global-postgresql-backup/handoff-bootstrap-review.md`
- `openspec/changes/add-open-source-global-postgresql-backup/main-integration-review-20261201.md`
- `openspec/changes/add-open-source-global-postgresql-backup/proposal.md`
- `openspec/changes/add-open-source-global-postgresql-backup/publication-scope-review.md`
- `openspec/changes/add-open-source-global-postgresql-backup/selective-recovery-operational-preflight.md`
- `openspec/changes/add-open-source-global-postgresql-backup/specs/deployment-operations/global-postgresql-backup/spec.md`
- `openspec/changes/add-open-source-global-postgresql-backup/specs/platform-admin/owner-console/spec.md`
- `openspec/changes/add-open-source-global-postgresql-backup/tasks.md`
- `openspec/changes/add-open-source-global-postgresql-backup/validation-results.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/.openspec.yaml`
- `openspec/changes/add-protected-global-postgresql-backup-release/candidate-path-reconciliation-20261201.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/compose-model-validation.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/design.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/host-model-proof-20261201.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/model-adoption-local-validation.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/path-allowlists.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/proposal.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/provisioning-and-scope-review-20261201.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/release-reconciliation-queue.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/specs/deployment-operations/spec.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/tasks.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/validation.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/writer-model-reconciliation-20261201.md`
- `openspec/changes/add-protected-global-postgresql-backup-release/writer-runtime-inventory-20261201.md`
- `openspec/changes/fix-production-sales-financial-filters/.openspec.yaml`
- `openspec/changes/fix-production-sales-financial-filters/design.md`
- `openspec/changes/fix-production-sales-financial-filters/proposal.md`
- `openspec/changes/fix-production-sales-financial-filters/specs/gallery-sales/payment-operations-dashboard/spec.md`
- `openspec/changes/fix-production-sales-financial-filters/tasks.md`
- `openspec/changes/fix-production-sales-financial-filters/validation.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/.openspec.yaml`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/design.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/proposal.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/billing/photographer-credit-wallet/spec.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/deployment-operations/spec.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/specs/media-storage/protected-previews/spec.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/tasks.md`
- `openspec/changes/fix-production-upload-worker-and-owner-feedback/validation.md`
- `openspec/changes/integrate-rclone-media-archive-storage/.openspec.yaml`
- `openspec/changes/integrate-rclone-media-archive-storage/design.md`
- `openspec/changes/integrate-rclone-media-archive-storage/proposal.md`
- `openspec/changes/integrate-rclone-media-archive-storage/specs/media-storage/gallery-media-archive/spec.md`
- `openspec/changes/integrate-rclone-media-archive-storage/specs/media-storage/rclone-media-archive-storage/spec.md`
- `openspec/changes/integrate-rclone-media-archive-storage/tasks.md`
- `openspec/changes/integrate-rclone-media-archive-storage/validation.md`
- `openspec/changes/prove-open-source-backup-and-recovery/design.md`
- `openspec/changes/prove-open-source-backup-and-recovery/local-integrated-validation.md`
- `openspec/changes/prove-open-source-backup-and-recovery/local-integration-plan.md`
- `openspec/changes/prove-open-source-backup-and-recovery/operational-inventory-20261201.md`
- `openspec/changes/prove-open-source-backup-and-recovery/specs/media-storage/open-source-backup-recovery-proof/spec.md`
- `openspec/changes/prove-open-source-backup-and-recovery/tasks.md`
- `openspec/changes/reconcile-production-hotfixes-into-saas/.openspec.yaml`
- `openspec/changes/reconcile-production-hotfixes-into-saas/design.md`
- `openspec/changes/reconcile-production-hotfixes-into-saas/proposal.md`
- `openspec/changes/reconcile-production-hotfixes-into-saas/specs/hotfix-reconciliation/spec.md`
- `openspec/changes/reconcile-production-hotfixes-into-saas/tasks.md`
- `openspec/changes/reconcile-production-hotfixes-into-saas/validation.md`
- `openspec/changes/use-finite-owner-credits/conversion-preflight.md`
- `openspec/changes/use-finite-owner-credits/design.md`
- `openspec/changes/use-finite-owner-credits/inventory.md`
- `openspec/changes/use-finite-owner-credits/proposal.md`
- `openspec/changes/use-finite-owner-credits/specs/billing/photographer-credit-wallet/spec.md`
- `openspec/changes/use-finite-owner-credits/specs/media-storage/media-archive/spec.md`
- `openspec/changes/use-finite-owner-credits/tasks.md`
- `scripts/dependency_release.py`
- `scripts/deploy-prod-app-services.sh`
- `scripts/global_postgresql_backup_release.py`
- `scripts/global_postgresql_backup_runtime.py`
- `scripts/install-prod-app-compose-bridge.sh`
- `scripts/inventory-dependency-runtimes.py`
- `scripts/production-preflight-ssh-wrapper.sh`
- `scripts/production_app_compose_bridge.py`
- `scripts/production_app_preflight_support.py`
- `scripts/prove_global_postgresql_backup.py`
- `scripts/prove_global_postgresql_backup_retention.py`
- `scripts/prove_global_postgresql_tenant_recovery.py`
- `scripts/prove_integrated_backup_media.py`
- `scripts/prove_rclone_media_archive_local_copy.py`
- `scripts/reset_homolog_owner.py`
- `scripts/restore_global_postgresql_backup.py`
- `scripts/run-selective-postgresql-handoff.sh`
- `scripts/selective_postgresql_bundle.py`
- `scripts/selective_postgresql_handoff.py`
- `scripts/selective_postgresql_host.py`
- `scripts/selective_postgresql_isolator.py`
- `scripts/send_selective_postgresql_receipt.py`
- `scripts/smoke_backup_worker_tools.sh`
- `scripts/test_dependency_release.py`
- `scripts/test_global_postgresql_backup_adoption.py`
- `scripts/test_global_postgresql_backup_release.py`
- `scripts/test_global_postgresql_backup_runtime.py`
- `scripts/test_production_app_preflight_support.py`
- `scripts/test_production_app_preflight_support_workflow.py`
- `scripts/test_production_release_workflow_policy.py`
- `scripts/test_prove_global_postgresql_backup.py`
- `scripts/test_python_security_release.py`
- `scripts/test_selective_postgresql_bundle.py`
- `scripts/test_selective_postgresql_handoff.py`
- `scripts/test_selective_postgresql_host.py`
- `scripts/test_selective_postgresql_isolator.py`
- `scripts/test_upload_lock_postgres.py`
- `openspec/changes/add-protected-global-postgresql-backup-release/maintenance-window-plan.md`
- `scripts/global_postgresql_host_drain.py`
- `scripts/global_postgresql_host_observation.py`
- `scripts/global_postgresql_initial_quiescence.py`
- `scripts/global_postgresql_legacy_preview.py`
- `scripts/global_postgresql_maintenance.py`
- `scripts/global_postgresql_maintenance_executor.py`
- `scripts/global_postgresql_maintenance_model.py`
- `scripts/global_postgresql_quiescence.py`
- `scripts/global_postgresql_writer_models.py`
- `scripts/test_global_postgresql_host_drain.py`
- `scripts/test_global_postgresql_host_observation.py`
- `scripts/test_global_postgresql_initial_quiescence.py`
- `scripts/test_global_postgresql_legacy_preview.py`
- `scripts/test_global_postgresql_maintenance.py`
- `scripts/test_global_postgresql_maintenance_executor.py`
- `scripts/test_global_postgresql_maintenance_model.py`
- `scripts/test_global_postgresql_quiescence.py`
- `scripts/test_global_postgresql_writer_models.py`
- `scripts/global_postgresql_publication_models.py`
- `scripts/test_global_postgresql_publication_models.py`
- `scripts/global_postgresql_publication_program.py`
- `scripts/global_postgresql_publication_executor.py`
- `scripts/test_global_postgresql_publication_program.py`
- `scripts/global_postgresql_publication_state.py`
- `scripts/test_global_postgresql_publication_state.py`
- `.github/workflows/global-postgresql-publication.yml`
- `scripts/global_postgresql_publication_caller.py`
- `scripts/launch_global_postgresql_publication.sh`
- `scripts/render_global_postgresql_publication_request.py`
- `scripts/test_global_postgresql_publication_caller.py`
- `.github/workflows/global-postgresql-compatibility.yml`
- `scripts/global_postgresql_facial_compatibility.py`
- `scripts/test_global_postgresql_facial_compatibility.py`

## Paths compartilhados resolvidos

- `frontend/app/admin/platform/page.tsx` — somente B1; excluído de W1.
- `frontend/app/admin/platform/platform-console.module.css` — somente B1; excluído de W1.

## Fora destes bundles

A change local `set-photographer-brand-palettes` e a migration `20261129_0130_photographer_appearance_palette.py` não pertencem às referências de origem acima. Devem permanecer fora de W1/B1 até existir uma entrada versionada com SHA/PR e um caminho de migration revisado; não podem entrar implicitamente na allowlist por estarem presentes na worktree candidata.

Este snapshot registra paths e blobs das fontes W1; ainda não é o manifesto do SHA integrado. A task 1.3 deve vincular o SHA final, run de CI, inventário, fingerprint e bundle, provando recusa de evidência divergente. Tasks 2.1–2.4 e 3.1–3.6 seguem condicionadas a revisão e gates próprios.

## Snapshot de blobs das fontes W1 — 30/11/2026

Este bloco vincula cada path da allowlist à árvore do head da PR de origem; não representa os blobs do SHA integrado final. Os SHAs de head e bases estão na tabela de origem acima. As PRs permanecem draft; a seleção/revisão do bundle W1 e o recálculo do manifesto final continuam pendentes.

- #458: 113 paths de origem; 111 entram na unidade W1 e os dois paths compartilhados da Plataforma ficam exclusivamente em B1.
- #460: 14 paths; #461: 19 paths. O mapa abaixo contém 144 pares fonte/path/blob (111 + 14 + 19). Todos os paths estão adicionados ou modificados; não houve remoção.
- Cinco paths aparecem em duas fontes e têm blobs diferentes entre os heads. O mapa preserva ambas as versões e não resolve a integração.

| Fonte | Estado | Path | Blob SHA-1 Git |
|---|---|---|---|
| #458 | modified | frontend/app/(public)/admin/account-action.tsx | f1726223e92be2cf315b341401b4598f406c1a5c |
| #458 | modified | frontend/app/admin/admin-navigation.test.tsx | 14bafa225d3f4bc4419c96fd6e970eb6b559a598 |
| #458 | modified | frontend/app/admin/admin-navigation.tsx | 238d95922829c5a84124862dd29ab6dd7ed46efa |
| #458 | added | frontend/app/admin/catalog.module.css | 6ec240cddfeea8dc04886abafcc1efc62b03e43d |
| #458 | modified | frontend/app/admin/clients/client-controls.tsx | e891246feeb23d0ec6225b8aa4cf6ee3999e1e93 |
| #458 | modified | frontend/app/admin/clients/client-directory.test.tsx | b3fa349614e53f3c96ab8f70b44fbed2da13aa48 |
| #458 | modified | frontend/app/admin/clients/client-directory.tsx | 665ed6f96dcb79738056c4a4f48a2c6b14d21ee3 |
| #458 | modified | frontend/app/admin/credits/credits.module.css | 5ea1f2c1c5c56b0e81fa28a6ae003cf809ea601f |
| #458 | modified | frontend/app/admin/credits/owner-credit-operations.module.css | a3b1d0eecd54db0a5d68762fe61e0e405a23db6c |
| #458 | modified | frontend/app/admin/credits/owner-credit-operations.tsx | 61865c6ba71a9b923540bccec94a7aa773a3bd78 |
| #458 | modified | frontend/app/admin/credits/owner-media-archive-recoveries.module.css | 2bb53d300ac8f9748aeb299a1dc8eb1746c66216 |
| #458 | modified | frontend/app/admin/credits/owner-media-archive-recoveries.tsx | 908e86ad66f700e7f3bc6ece63eccc38a3de4570 |
| #458 | modified | frontend/app/admin/credits/page.tsx | 7d0073604cf32280cd7ca2ac6021d9e28d073d8f |
| #458 | added | frontend/app/admin/galleries/[galleryId]/orders/gallery-orders.module.css | 868d7c08b413d33bea5c6cb2023cb762f66dbd30 |
| #458 | modified | frontend/app/admin/galleries/[galleryId]/orders/orders.test.tsx | 913f80ac69d82818783dae3eb296f9d40539fd76 |
| #458 | modified | frontend/app/admin/galleries/[galleryId]/orders/page.tsx | 7a26b436e68e42b8a8eddea585a1d443940aee7b |
| #458 | modified | frontend/app/admin/galleries/[galleryId]/page.tsx | db5a3830b10973e36588ee19ac0bfcdfec1c4530 |
| #458 | modified | frontend/app/admin/galleries/[galleryId]/pricing/page.tsx | bbaf506f7b5936264307d32c6b8a8627d2c57298 |
| #458 | added | frontend/app/admin/galleries/[galleryId]/private-gallery.module.css | 348f2a430e25e2800ff7f4aa2f38797a727d52d6 |
| #458 | modified | frontend/app/admin/galleries/galleries.test.tsx | 2211c56f32151ee0769b8e0642f6679c7e6589ad |
| #458 | modified | frontend/app/admin/galleries/gallery-editor.test.tsx | 9060cadeee0d7bb918ce421b25fe474af9268b91 |
| #458 | added | frontend/app/admin/galleries/new/new-gallery.module.css | 69c4adf5e8b2c1760472db522f3089a2e082b814 |
| #458 | added | frontend/app/admin/galleries/new/page.test.tsx | a664ec9d5a04304fda5dc3ba3dcc439f400ca673 |
| #458 | modified | frontend/app/admin/galleries/new/page.tsx | b7fd666b5777675451dc36a9c694d22a1698b61e |
| #458 | modified | frontend/app/admin/galleries/page.tsx | 54a7f8acc684790e3514957580cfec310f83242f |
| #458 | modified | frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.tsx | fb01246de2fec4d8f3513a745ead5a8ab83f63e2 |
| #458 | added | frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-settings-step.module.css | a42b8da0798ef2bac4ba014c833c87ab896239d3 |
| #458 | modified | frontend/app/admin/galleries/sources/[sourceId]/page.tsx | 085d417e31c24bef43b949a3f26854f34d33686a |
| #458 | modified | frontend/app/admin/galleries/sources/[sourceId]/preview/page.test.tsx | 8312ae7d9aebd00f49fb87c3e69777b2f416d2b8 |
| #458 | modified | frontend/app/admin/galleries/sources/[sourceId]/preview/page.tsx | 6be158085e4d8b76eb4d1c6174de99df9826b664 |
| #458 | added | frontend/app/admin/galleries/sources/[sourceId]/preview/preview.module.css | 65e43c3837948006f53df7557b375ac028cf89d2 |
| #458 | added | frontend/app/admin/galleries/sources/[sourceId]/source-summary.module.css | 50437837caa5512f1aa2600475f623e1b10d0598 |
| #458 | added | frontend/app/admin/layout.test.tsx | a4ae4342cf74a4469da4a39bc720e71509b0e6b3 |
| #458 | modified | frontend/app/admin/layout.tsx | e10ab0b36221a72d77edd268daf1704c9d86e45e |
| #458 | modified | frontend/app/admin/notifications/notifications.module.css | b255fc743da7bf66f51704c35a1c005eeef4f059 |
| #458 | modified | frontend/app/admin/notifications/page.test.tsx | 629891358ce3d252732280546494dee7a47be12e |
| #458 | modified | frontend/app/admin/notifications/page.tsx | 6bed4a61661fbf492a0dea1b8c114f4897e39822 |
| #458 | added | frontend/app/admin/overview-assets/LICENSE-Material-Symbols.txt | 7a4a3ea2424c09fbe48d455aed1eaa94d9124835 |
| #458 | added | frontend/app/admin/overview-assets/material-symbols.woff2 | 1e9df6242d33963e5921a00908cae2008bb8a23e |
| #458 | added | frontend/app/admin/overview-assets/OFL-Plus-Jakarta-Sans.txt | cd444675c2836662f94e266a2e5a0d40198e3ae7 |
| #458 | added | frontend/app/admin/overview-assets/plus-jakarta-sans-latin.woff2 | a180dc40f205fc48979a75ccbe8a10221a71a4ba |
| #458 | added | frontend/app/admin/overview-icon.tsx | 2464f668efc061f843577ad9d43772f7ee585d6c |
| #458 | added | frontend/app/admin/overview-shell.test.tsx | 2a802f1e12a8fcfdbba83845b88a30226ec6809f |
| #458 | added | frontend/app/admin/overview-shell.tsx | 90704d954af9f3acbdbcbc23cc8338df004ca6f3 |
| #458 | added | frontend/app/admin/overview.module.css | d1defd89cf05ddf65042c2f1d08f743bbed2756f |
| #458 | modified | frontend/app/admin/page.test.tsx | 02a893a047eb5be45e2a554748fc7397e538525b |
| #458 | modified | frontend/app/admin/page.tsx | 73619d28825b541e18ef873a22aaf0e07ec8178a |
| #458 | modified | frontend/app/admin/payments/page.test.tsx | b9ff94846235f3a22647be8525181080197fc458 |
| #458 | modified | frontend/app/admin/payments/page.tsx | c677d3dd27a1d043b0e054bf910bce9032ff88b4 |
| #458 | modified | frontend/app/admin/payments/payments.module.css | 8d05ba4dd819b19e8177027bf115c7206a07a865 |
| #458 | added | frontend/app/admin/photographer-shell-routes.ts | 599b7936c193ab533365f9b2d47b6c38c3e28327 |
| #458 | modified | frontend/app/admin/platform/console-link.tsx | 3a6063f903ba790836d48ec13c07fe76d86fa6d6 |
| #458 | modified | frontend/app/admin/platform/google-drive-connect.tsx | 07b5b4649dd9b6953adfcd3179cf25acae56b2ae |
| #458 | modified | frontend/app/admin/platform/photographer-access-recovery.module.css | 91b6cb71eea7a2e08f0bf21b164f0b1df9a53c2f |
| #458 | modified | frontend/app/admin/platform/photographer-access-recovery.tsx | 3913cb65edc86572062c7e16d6f7b6cd9d61733b |
| #458 | modified | frontend/app/admin/platform/photographer-terms-editor.tsx | fdb89fb771fcc3b508a4509d7636a04ddfc30754 |
| #458 | modified | frontend/app/admin/platform/photographer-terms-history.tsx | a1ecb536c311c36b26db6d992f06adb07d7b4c24 |
| #458 | modified | frontend/app/admin/platform/photographer-totp-support.tsx | ce875feb9f47b2e84578b91bf2e697193ba83522 |
| #458 | modified | frontend/app/admin/platform/tenant-closure-console.module.css | cc694d7f9364f5ca72b2acde632dda3622a2ccb6 |
| #458 | modified | frontend/app/admin/platform/tenant-closure-console.test.tsx | 4e417ebbfd86d6a5d43ee4ebd7178720f7b8c58d |
| #458 | modified | frontend/app/admin/platform/tenant-closure-console.tsx | b6a96ede3db2a95fe3d10affd4629047486221d4 |
| #458 | modified | frontend/app/admin/previews/page.tsx | 74e603e8e91c483c3e1315d21278d2e8ead694f0 |
| #458 | added | frontend/app/admin/previews/previews.module.css | 8f7885aa093b4f6d5a0a430cbc1e20ae94d17b49 |
| #458 | modified | frontend/app/admin/pricing/page.tsx | 419460b0317b689e6683236cdcab97f0e27fceb8 |
| #458 | added | frontend/app/admin/pricing/pricing.module.css | 7ac7c390c61e8c086d0a6589a76de7eb1abbbd2c |
| #458 | modified | frontend/app/admin/settings/page.test.tsx | 40d8409fb2a06c2d8d5cb06712d9323583b6ea62 |
| #458 | modified | frontend/app/admin/settings/page.tsx | ba507718d2bc8cc954909535f88485ba49773623 |
| #458 | modified | frontend/app/admin/settings/settings-page.module.css | 41ce39e38a8bc1fa8c3345b9dd3c79021887838b |
| #458 | modified | frontend/app/admin/system-monitor/monitor-link.tsx | 92cd696f0fda05b0e35d3ee52880740049f2f4b0 |
| #458 | added | frontend/app/appearance-toolbar.tsx | a2af24300364428e68caaf6264c2a227c19df3e6 |
| #458 | modified | frontend/app/appearance.css | 23e169cb2fc9b6eb643173d07492fe65c51db391 |
| #458 | added | frontend/app/auth-entry.module.css | 9a814bbf4d9e4de17c8817d6ced3e727359f7ebe |
| #458 | modified | frontend/app/auth-entry.test.tsx | 9ee461fb07d4ddc26eb414b7f43e4934d5bc5e63 |
| #458 | modified | frontend/app/auth-entry.tsx | cd486097b03e01f037e0398bb942507f59c99005 |
| #458 | modified | frontend/app/gallery-presentation.test.tsx | abbe4a20cd30e7456c4fe7019164ae8b99217f68 |
| #458 | modified | frontend/app/gallery-presentation.tsx | 5376c69406aa4fc9ba90e508756cdbfa26d0b646 |
| #458 | modified | frontend/app/globals.css | 7239fd7a098a018e705b2450fe280d903f713d5d |
| #458 | modified | frontend/app/layout-system.test.ts | 2aac08fa6660a903157c7bea75f8f4c1fe81454e |
| #458 | modified | frontend/app/layout.tsx | f591196618ea271fec8cd4781d7ed212c18fc0a0 |
| #458 | added | frontend/app/library/cart/cart.module.css | 68789e9c3049a1b50ed1075f479c3af049fafe5e |
| #458 | modified | frontend/app/library/cart/cart.test.tsx | 05eb0d4721b7080d562428f04825fe4ea46492ac |
| #458 | modified | frontend/app/library/cart/page.tsx | 10ba1e494f64745542ace47840a791e0871d21cb |
| #458 | added | frontend/app/library/library.module.css | 313223edf2ba3fb5d55b337362884e1d2ba9ce91 |
| #458 | modified | frontend/app/library/library.test.tsx | 6a00e22454d2fd10292a0869fce91877499e2c2c |
| #458 | modified | frontend/app/library/page.tsx | 843a7fc855614de57a4407f4d93ee2688366be8d |
| #458 | modified | frontend/app/library/purchases/page.tsx | 6a178738abbd8601287bd923c2af34ee704c8459 |
| #458 | added | frontend/app/library/purchases/purchases.module.css | 9131c64823c24a6279e380386e4dfcb9c70e395d |
| #458 | modified | frontend/app/protected-photo-viewer.tsx | e161068d2a2aaf02885054c7b584469a7e9dbfbe |
| #458 | added | frontend/app/public-galleries/[galleryId]/gallery.module.css | babd0f2f1f4711e99b72824dfd1c40e70d1b6df1 |
| #458 | modified | frontend/app/public-galleries/[galleryId]/page.tsx | d1205ee081909fe38caa24e5882c0010a865df85 |
| #458 | modified | frontend/app/public-galleries/public-gallery.test.tsx | 6c3daafb15b36c26fb43069588fbf0bc74ab04eb |
| #458 | modified | frontend/app/pwa-contract.test.ts | 7714e8165e224b455537e052ab798cfa79680884 |
| #458 | modified | frontend/app/theme-control.tsx | 319124d243d245c675a7b2cfea1821ac5942381e |
| #458 | modified | frontend/app/ui-kit.tsx | 35ea6b3b09dd1b756366b7c88120fd4e0599ee97 |
| #458 | modified | frontend/app/visual-hierarchy.css | e9d11ff6a5715216e8fa872faf773f4cf29e353a |
| #458 | added | frontend/public/login-editorial.webp | ee6d1aba8d82976271378ce024a5f3087146a283 |
| #458 | added | openspec/changes/refresh-owner-credit-operations/design.md | 707b27812b6b262d9d3b2dca1908aad5bd84b41a |
| #458 | added | openspec/changes/refresh-owner-credit-operations/proposal.md | f9f3d8a3563b43447e35c4415956cd2cf4b08280 |
| #458 | added | openspec/changes/refresh-owner-credit-operations/specs/platform-admin/owner-console/spec.md | 9e9f53c7c1340428a7be776919b54fa0bece4bd2 |
| #458 | added | openspec/changes/refresh-owner-credit-operations/tasks.md | e5c69e33450432730a3bcfcb67d0ddcfed188fb8 |
| #458 | added | openspec/changes/refresh-photographer-overview/.openspec.yaml | 8c7aa0b954f0949065c9f148c341d529afc06507 |
| #458 | added | openspec/changes/refresh-photographer-overview/design.md | 94824b59e542545d98e9e3ca2116c09fab18b5d5 |
| #458 | added | openspec/changes/refresh-photographer-overview/proposal.md | f58d72a14692589b15417ffdc0c28d47e2347185 |
| #458 | added | openspec/changes/refresh-photographer-overview/specs/auth/spec.md | 7c00dddf065f053e47476f7609a104aabdc9882b |
| #458 | added | openspec/changes/refresh-photographer-overview/specs/gallery-sales/operational-gallery-interface/spec.md | 6201a464dd1eaa4ff6806ef6356fee958c261cea |
| #458 | added | openspec/changes/refresh-photographer-overview/specs/gallery-sales/original-gallery-experience/spec.md | 1ca8102ba95b10522f07799cff14eeaac4a90290 |
| #458 | added | openspec/changes/refresh-photographer-overview/tasks.md | e15265252ab9a0bea4ed1373f0881e082d37f65c |
| #458 | added | openspec/changes/refresh-platform-owner-console/design.md | e6701cb841d38a7029bb2f125af009d052fa1ca4 |
| #458 | added | openspec/changes/refresh-platform-owner-console/proposal.md | 77af2aea1d84126c06461d5bafb2fbbea91e3185 |
| #458 | added | openspec/changes/refresh-platform-owner-console/specs/platform-admin/owner-console/spec.md | b93600caaa08de0643f4986e3bb5fb5a55ab4070 |
| #458 | added | openspec/changes/refresh-platform-owner-console/tasks.md | 4fe3510aa2de62e65959f67d39bdabb0d920c637 |
| #460 | modified | frontend/app/admin/galleries/gallery-editor.test.tsx | 462f98c7861615fe1591cafed8f370f0cfd2da0a |
| #460 | modified | frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.tsx | 45b402f8adc295d9f21f87ec1a357623d8a096fb |
| #460 | added | frontend/app/admin/galleries/sources/[sourceId]/edit/gallery-editor.upload-terms.test.tsx | 3214d0d9f8be6113fcd28884e73654513fcef4a7 |
| #460 | added | frontend/app/admin/photographer-upload-terms-dialog.module.css | 3e33e26814e7ca8fb0e902ea1e71033db4ee366a |
| #460 | added | frontend/app/admin/photographer-upload-terms-dialog.test.tsx | 87b89fb39ab0a624998059d45eacdde2575bc3b6 |
| #460 | added | frontend/app/admin/photographer-upload-terms-dialog.tsx | a44b2265e61d4738516382904fbd1d7c832ad09b |
| #460 | modified | frontend/app/upload-jpeg.test.ts | a502335a926b5f25e97da8f8283b9787739e78d1 |
| #460 | modified | frontend/app/upload-jpeg.ts | 6263b9e47c51e49a00a97a5a95a2399aa1e18e39 |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/.openspec.yaml | d24126c020d71bde36d89e622a43da808991f3da |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/design.md | 97c1fc372af75b71351cb68a8ed38a583461571d |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/proposal.md | 11a06b5db9aad32ea88fb1ab9a11b21b7919b198 |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/specs/billing/mercadopago-credit-purchases/spec.md | fd197a18ce7ea72488aec2be678076b2c75a8aaf |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/specs/photographer-onboarding/spec.md | 57cf4041fbca2957124bd9d5549dc0d64942fe86 |
| #460 | added | openspec/changes/show-terms-before-photographer-upload/tasks.md | aa98585b9a84c156cbe22d0d6657218d7f0c45f9 |
| #461 | modified | backend/app/media_archive_billing.py | 79eb7fdd2fe84fca07b4959f0416d5e7508d4e4e |
| #461 | modified | backend/app/mercadopago_credit_purchases.py | a57019b6b6c52dd5635c4d73f783c9a7b5f7cb84 |
| #461 | added | backend/app/owner_wallet_conversion.py | 7de75e025bf30d842116aaedaf2315e2078d69f9 |
| #461 | modified | backend/tests/test_media_archive_billing.py | 74f8d08c0b0e727d27b84c3f5d9466129220757f |
| #461 | modified | backend/tests/test_mercadopago_credit_purchases.py | 33cb7d396d97b57b6fb38366d3cc75ff7a025f56 |
| #461 | added | backend/tests/test_owner_wallet_conversion.py | a1ded589ab734949fae4a51ec837be125a65d949 |
| #461 | modified | backend/tests/test_photographer_credits.py | 275034ce02b1afee545e191b4294d3728a292294 |
| #461 | modified | frontend/app/admin/credits/credit-shortfall-notice.tsx | 821b38a871059619895a2b867dbca0495b148564 |
| #461 | modified | frontend/app/admin/credits/page.test.tsx | dcf0c92ef665227d17a286fcd2ac0ea8731170cb |
| #461 | modified | frontend/app/admin/credits/page.tsx | 45693ff50bf7cd7a3354ad71fa58ced7e04fa0b5 |
| #461 | modified | frontend/app/admin/page.test.tsx | 52b8c143c667522cdad2bf36751d7c4086905788 |
| #461 | modified | frontend/app/admin/page.tsx | 7c1ef5b3d87d3db31b06304527bd9aa92e9c69a9 |
| #461 | added | openspec/changes/use-finite-owner-credits/conversion-preflight.md | 2cb0fbf3e48dc4e347951fd302f366b032c97eda |
| #461 | added | openspec/changes/use-finite-owner-credits/design.md | e6a87a0b467818519b7f36bf6f0f0a5090b43600 |
| #461 | added | openspec/changes/use-finite-owner-credits/inventory.md | 378cc4650f67699d8b5bc23362919953eda64364 |
| #461 | added | openspec/changes/use-finite-owner-credits/proposal.md | 7ee158815ead3f679929358333a850121b0310d0 |
| #461 | added | openspec/changes/use-finite-owner-credits/specs/billing/photographer-credit-wallet/spec.md | b323d3a5ae921bbe6a29b997770629dc4d546b81 |
| #461 | added | openspec/changes/use-finite-owner-credits/specs/media-storage/media-archive/spec.md | 57883e496c64b013d3acd444d4fbb21549bf56ff |
| #461 | added | openspec/changes/use-finite-owner-credits/tasks.md | e6587371c8658156ec2473526abb523edbcb6dab |
