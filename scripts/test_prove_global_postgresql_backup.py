from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prove_global_postgresql_backup import (
    APPLICATION_FIXTURE_DOMAINS,
    ProofFailure,
    _assert_synthetic_application_role_profile,
    _cancelled_preview_adjustment_fixture,
    _completed_asset_file_cleanup_fixture,
    _copy_synthetic_repository,
    _development_whatsapp_channel_fixture,
    _disabled_raw_development_settings_fixture,
    _fixture_row_summary,
    _fixture_uuid,
    _global_backup_receipt_fixture,
    _inert_payment_message_template_fixture,
    _inventory_delta_summary,
    _legacy_payment_without_provider_issue_fixture,
    _no_owner_profile_summary,
    _normalize_varchar_text_array_casts,
    _restore,
    _row_inventory_difference_summary,
    _schema_catalog_difference_summary,
    _unconfigured_global_pix_fixture,
    _validate_inert_payment_message_template,
    _validate_unconfigured_global_pix_state,
    _verify_release_archive_member,
)


class ApplicationFixtureDomainTests(unittest.TestCase):
    def test_global_backup_receipt_fixture_covers_verified_and_unknown_states(
        self,
    ) -> None:
        observed_at = datetime(2026, 11, 27, 12, tzinfo=UTC)
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")

        rows = _global_backup_receipt_fixture("synthetic-proof", tenant_id, observed_at)

        self.assertEqual([row["status"] for row in rows], ["validated", "unknown"])
        self.assertEqual([row["verified"] for row in rows], [True, False])
        self.assertEqual(rows[0]["scheduled_day"], observed_at.date())
        self.assertEqual(
            rows[1]["scheduled_day"], observed_at.date() - timedelta(days=1)
        )
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertEqual(rows[0]["snapshot_id"], "a" * 32)
        self.assertEqual(rows[1]["error_code"], "synthetic_readback_uncertain")

    def test_fixture_inventories_additional_safe_gallery_states(self) -> None:
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["tenant_credit_wallet_modes"],
            ("tenant_credit_wallet",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["disabled_payment_preferences"],
            ("payment_preferences",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["unconfigured_global_pix"],
            ("global_pix_settings",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["inert_payment_message_template"],
            ("payment_message_template",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["development_whatsapp_sandbox"],
            ("whatsapp_channel_settings",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["legacy_payment_without_provider_issue"],
            ("provider_payment",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["completed_asset_file_cleanup"],
            ("asset_file_cleanup",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["cancelled_preview_adjustment_queue"],
            ("preview_adjustment",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["tenant_branding"],
            ("branding_settings",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["inactive_progressive_pricing"],
            ("progressive_pricing_preset", "progressive_pricing_tier"),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["revoked_gallery_capabilities"],
            ("gallery_access_capability",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["private_gallery_notifications"],
            ("gallery_membership_notification_outbox",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["private_upload_batches"],
            ("private_upload_batch", "private_upload_batch_asset"),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["derived_gallery_relationships"],
            (
                "derived_gallery",
                "derived_gallery_membership",
                "derived_gallery_photo",
                "derived_gallery_photo_origin",
            ),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["cold_media_notices"],
            ("media_archive_notice",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["cold_media_space_reservation"],
            ("media_archive_space_reservation",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["photographer_profile"],
            ("photographer_business_profile",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["gallery_processing_settings"],
            ("gallery_preview_settings", "folder_processing_settings"),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["gallery_access_lifecycle"],
            (
                "notification_milestone",
                "gallery_reopening_request",
                "gallery_reopening_notification_outbox",
            ),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["tenant_membership"], ("tenant_admin",)
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["gallery_lifecycle_history"],
            ("gallery_lifecycle_operation",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["disabled_legacy_preview_adjustment"],
            ("preview_adjustment_settings",),
        )
        self.assertEqual(
            APPLICATION_FIXTURE_DOMAINS["disabled_raw_development"],
            ("raw_development_settings",),
        )
        tables = [
            table for group in APPLICATION_FIXTURE_DOMAINS.values() for table in group
        ]
        self.assertEqual(len(tables), len(set(tables)))

    def test_fixture_domain_registry_matches_tenant_scoped_models_without_database_connection(
        self,
    ) -> None:
        backend_root = str(Path(__file__).resolve().parents[1] / "backend")
        inserted_backend_root = backend_root not in sys.path
        if inserted_backend_root:
            sys.path.insert(0, backend_root)
        try:
            with patch.dict("os.environ", {"DATABASE_URL": "sqlite://"}, clear=False):
                from app.auth import Base
        finally:
            if inserted_backend_root:
                sys.path.remove(backend_root)

        tenant_tables = {
            name
            for name, table in Base.metadata.tables.items()
            if table.c.get("tenant_id") is not None
        }
        fixture_tables = [
            name for group in APPLICATION_FIXTURE_DOMAINS.values() for name in group
        ]
        fixture_table_set = set(fixture_tables)

        self.assertEqual(len(tenant_tables), 114)
        self.assertEqual(len(fixture_tables), 67)
        self.assertEqual(len(fixture_table_set), len(fixture_tables))
        self.assertTrue(fixture_table_set <= tenant_tables)
        self.assertEqual(len(tenant_tables - fixture_table_set), 47)

    def test_raw_development_fixture_is_opted_out_and_has_no_source_data(self) -> None:
        observed_at = datetime(2026, 11, 29, 12, tzinfo=UTC)
        tenants = (
            uuid.UUID("00000000-0000-4000-8000-000000000001"),
            uuid.UUID("00000000-0000-4000-8000-000000000002"),
        )

        rows = [
            _disabled_raw_development_settings_fixture(tenant_id, observed_at)
            for tenant_id in tenants
        ]

        self.assertEqual([row["tenant_id"] for row in rows], list(tenants))
        for row in rows:
            self.assertEqual(row["id"], 1)
            self.assertIs(row["enabled"], False)
            self.assertEqual(row["selected_engine"], "lightcraft")
            self.assertEqual(row["release_check_status"], "unknown")
            self.assertEqual(row["updated_at"], observed_at)
            self.assertTrue(
                all(
                    row[field] is None
                    for field in (
                        "lightcraft_latest_stable_version",
                        "lightcraft_latest_stable_url",
                        "lightcraft_latest_stable_published_at",
                        "last_release_check_at",
                    )
                )
            )
        self.assertEqual(
            set(rows[0]),
            {
                "tenant_id",
                "id",
                "enabled",
                "selected_engine",
                "lightcraft_latest_stable_version",
                "lightcraft_latest_stable_url",
                "lightcraft_latest_stable_published_at",
                "last_release_check_at",
                "release_check_status",
                "updated_at",
            },
        )

    def test_whatsapp_channel_fixture_is_development_sandbox_without_credentials(
        self,
    ) -> None:
        first_tenant = uuid.UUID("00000000-0000-4000-8000-000000000001")
        second_tenant = uuid.UUID("00000000-0000-4000-8000-000000000003")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        first = _development_whatsapp_channel_fixture(
            "synthetic-proof", first_tenant, observed_at
        )
        second = _development_whatsapp_channel_fixture(
            "synthetic-proof", second_tenant, observed_at
        )

        self.assertEqual(first["tenant_id"], first_tenant)
        self.assertEqual(first["environment"], "development")
        self.assertEqual(first["status"], "sandbox")
        self.assertEqual(first["updated_at"], observed_at)
        for field in (
            "expected_phone_e164",
            "connected_phone_e164",
            "last_error",
            "last_checked_at",
        ):
            self.assertIsNone(first[field])
        self.assertEqual(
            first["id"],
            _fixture_uuid(
                "synthetic-proof", first_tenant, "development-whatsapp-channel"
            ),
        )
        self.assertNotEqual(first["id"], second["id"])

    def test_global_pix_fixture_is_unconfigured_and_contains_no_payment_data(
        self,
    ) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        admin_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        row = _unconfigured_global_pix_fixture(
            "synthetic-proof", tenant_id, admin_id, observed_at
        )

        self.assertEqual(row["tenant_id"], tenant_id)
        self.assertEqual(row["admin_user_id"], admin_id)
        self.assertEqual(row["singleton"], 1)
        self.assertEqual(row["status"], "unconfigured")
        self.assertEqual(row["version"], 0)
        self.assertEqual(row["legacy_group_count"], 0)
        for field in (
            "input_type",
            "pix_key",
            "copy_paste",
            "receiver_name",
            "receiver_city",
            "instructions",
        ):
            self.assertIsNone(row[field])

    def test_global_pix_fixture_preserves_only_existing_unconfigured_state(
        self,
    ) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        admin_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)
        row = _unconfigured_global_pix_fixture(
            "synthetic-proof", tenant_id, admin_id, observed_at
        )

        _validate_unconfigured_global_pix_state(row, admin_id)
        with self.assertRaisesRegex(
            ProofFailure, "synthetic_fixture_global_pix_state_unexpected"
        ):
            _validate_unconfigured_global_pix_state(
                {**row, "status": "active", "copy_paste": "synthetic-value"},
                admin_id,
            )
        with self.assertRaisesRegex(
            ProofFailure, "synthetic_fixture_global_pix_state_unexpected"
        ):
            _validate_unconfigured_global_pix_state(
                {**row, "pix_key": "synthetic-value"}, admin_id
            )

    def test_payment_message_template_fixture_is_tenant_scoped_and_inert(self) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        other_tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000003")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        row = _inert_payment_message_template_fixture(
            "synthetic-proof", tenant_id, observed_at
        )

        self.assertEqual(row["tenant_id"], tenant_id)
        self.assertEqual(row["kind"], "confirmed")
        self.assertEqual(
            row["body"], "Mensagem sintética: pedido {{pedido}} confirmado."
        )
        _validate_inert_payment_message_template(row, tenant_id)
        for invalid in (
            {**row, "tenant_id": other_tenant_id},
            {**row, "kind": "refused"},
            {**row, "body": "conteúdo inesperado"},
        ):
            with self.assertRaisesRegex(
                ProofFailure, "synthetic_fixture_payment_template_state_unexpected"
            ):
                _validate_inert_payment_message_template(invalid, tenant_id)

    def test_legacy_payment_fixture_never_claims_provider_issue_or_confirmation(
        self,
    ) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        client_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        row = _legacy_payment_without_provider_issue_fixture(
            "synthetic-proof",
            tenant_id,
            client_id,
            observed_at,
            total_cents=500,
        )

        self.assertEqual(row["provider"], "infinitepay")
        self.assertEqual(row["state"], "failed_before_issue")
        self.assertEqual(row["total_cents"], 500)
        self.assertIsNone(row["provider_transaction_nsu"])
        self.assertIsNone(row["confirmed_at"])
        self.assertEqual(row["created_at"], observed_at)
        self.assertTrue(row["checkout_key"].startswith("synthetic-before-issue-"))

    def test_cleanup_fixture_is_terminal_and_confined_to_its_synthetic_tenant(
        self,
    ) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        row = _completed_asset_file_cleanup_fixture(
            "synthetic-proof", tenant_id, observed_at
        )

        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["attempts"], 1)
        self.assertEqual(
            row["paths"],
            [
                {
                    "root": "source",
                    "path": f"tenants/{tenant_id}/synthetic-proof/synthetic-proof/removed.jpg",
                }
            ],
        )
        self.assertEqual(row["completed_at"], observed_at)

    def test_preview_adjustment_fixture_is_cancelled_without_output_or_lease(
        self,
    ) -> None:
        tenant_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
        photo_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
        observed_at = datetime(2026, 11, 28, 12, tzinfo=UTC)

        row = _cancelled_preview_adjustment_fixture(
            "synthetic-proof", tenant_id, photo_id, observed_at
        )

        self.assertEqual(row["status"], "cancelled")
        self.assertEqual(row["attempts"], 0)
        self.assertEqual(
            row["fingerprint"],
            hashlib.sha256(
                f"synthetic-cancelled-preview:synthetic-proof:{tenant_id}".encode()
            ).hexdigest(),
        )
        self.assertIsNone(row["claim_token"])
        self.assertIsNone(row["relative_path"])
        self.assertIsNone(row["last_error"])


class SyntheticFixtureIdTests(unittest.TestCase):
    def test_fixture_ids_are_deterministic_and_tenant_scoped(self) -> None:
        first_tenant = uuid.UUID("00000000-0000-0000-0000-000000000001")
        second_tenant = uuid.UUID("00000000-0000-0000-0000-000000000002")

        first = _fixture_uuid("a1b2c3d4e5f6", first_tenant, "photo")

        self.assertEqual(first, _fixture_uuid("a1b2c3d4e5f6", first_tenant, "photo"))
        self.assertNotEqual(
            first, _fixture_uuid("a1b2c3d4e5f6", first_tenant, "client")
        )
        self.assertNotEqual(
            first, _fixture_uuid("a1b2c3d4e5f6", second_tenant, "photo")
        )

    def test_fixture_summary_hides_tenant_ids_and_keeps_counts(self) -> None:
        tenant_id = "00000000-0000-0000-0000-000000000001"

        summary = _fixture_row_summary({"client": {tenant_id: 1, "tenant-two": 2}})

        self.assertEqual(
            summary["client"],
            {"tenants_with_rows": 2, "rows_per_tenant": [1, 2], "total_rows": 3},
        )
        self.assertNotIn(tenant_id, repr(summary))


class RunnerToolProvenanceTests(unittest.TestCase):
    def test_release_archive_digest_and_extracted_executable_must_match(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pyp-runner-tool-test-") as directory:
            root = Path(directory)
            archive_path = root / "release.zip"
            executable_path = root / "runner.exe"
            release_bytes = b"synthetic official executable fixture"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("tools/runner.exe", release_bytes)
            executable_path.write_bytes(release_bytes)
            archive_sha256 = hashlib.sha256(archive_path.read_bytes()).hexdigest()

            _verify_release_archive_member(
                archive_path,
                executable_path,
                expected_archive_sha256=archive_sha256,
            )

            executable_path.write_bytes(b"different executable")
            with self.assertRaisesRegex(
                ProofFailure, "runner_executable_not_from_release_archive"
            ):
                _verify_release_archive_member(
                    archive_path,
                    executable_path,
                    expected_archive_sha256=archive_sha256,
                )

    def test_release_archive_digest_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pyp-runner-tool-test-") as directory:
            root = Path(directory)
            archive_path = root / "release.zip"
            executable_path = root / "runner.exe"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("runner.exe", b"synthetic")
            executable_path.write_bytes(b"synthetic")

            with self.assertRaisesRegex(
                ProofFailure, "runner_release_archive_digest_mismatch"
            ):
                _verify_release_archive_member(
                    archive_path,
                    executable_path,
                    expected_archive_sha256="0" * 64,
                )


class SyntheticRepositoryPortabilityTests(unittest.TestCase):
    def test_copy_preserves_repository_bytes_at_a_distinct_temp_root_path(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="pyp-restic-relocation-test-"
        ) as directory:
            root = Path(directory)
            source = root / "repository-source"
            source.mkdir()
            (source / "config").write_bytes(b"synthetic encrypted repo config")
            pack = source / "data" / "pack"
            pack.mkdir(parents=True)
            (pack / "synthetic-pack").write_bytes(b"synthetic encrypted pack bytes")
            destination = root / "repository-relocated"

            copied_count = _copy_synthetic_repository(
                source, destination, temp_root=root
            )

            self.assertEqual(copied_count, 2)
            self.assertEqual(
                (source / "config").read_bytes(),
                (destination / "config").read_bytes(),
            )
            self.assertEqual(
                (pack / "synthetic-pack").read_bytes(),
                (destination / "data" / "pack" / "synthetic-pack").read_bytes(),
            )

    def test_copy_rejects_destination_outside_temp_root(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="pyp-restic-relocation-test-"
        ) as directory:
            root = Path(directory)
            source = root / "repository-source"
            source.mkdir()
            (source / "config").write_bytes(b"synthetic")

            with self.assertRaisesRegex(ProofFailure, "runner_repository_path_invalid"):
                _copy_synthetic_repository(
                    source,
                    root.parent / "repository-outside",
                    temp_root=root,
                )

    def test_copy_rejects_existing_destination_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="pyp-restic-relocation-test-"
        ) as directory:
            root = Path(directory)
            source = root / "repository-source"
            destination = root / "repository-existing"
            source.mkdir()
            destination.mkdir()
            (source / "config").write_bytes(b"synthetic source")
            (destination / "keep").write_bytes(b"preserve destination")

            with self.assertRaisesRegex(ProofFailure, "runner_repository_path_invalid"):
                _copy_synthetic_repository(source, destination, temp_root=root)

            self.assertEqual(
                (destination / "keep").read_bytes(), b"preserve destination"
            )


class SchemaComparisonTests(unittest.TestCase):
    def test_synthetic_application_role_profile_requires_observed_attributes(
        self,
    ) -> None:
        profile = (True, True, True, True, True, True, True, -1, True)
        _assert_synthetic_application_role_profile(
            {"roles": [("synthetic-app-role", *profile)]},
            "synthetic-app-role",
        )

        with self.assertRaisesRegex(
            ProofFailure, "synthetic_application_role_profile_unexpected"
        ):
            _assert_synthetic_application_role_profile(
                {"roles": [("synthetic-app-role", *profile[:-2], 0, True)]},
                "synthetic-app-role",
            )
        with self.assertRaisesRegex(
            ProofFailure, "synthetic_application_role_profile_unexpected"
        ):
            _assert_synthetic_application_role_profile(
                {"roles": [("synthetic-app-role", *profile[:-1], False)]},
                "synthetic-app-role",
            )

    def test_synthetic_application_role_profile_requires_one_matching_role(
        self,
    ) -> None:
        profile = (True, True, True, True, True, True, True, -1, True)
        with self.assertRaisesRegex(
            ProofFailure, "synthetic_application_role_profile_unexpected"
        ):
            _assert_synthetic_application_role_profile(
                {"roles": [("different-role", *profile)]}, "synthetic-app-role"
            )

    def test_row_inventory_difference_summary_reports_only_metadata(self) -> None:
        expected = {"proof_fixture.snapshot": {"count": 2, "sha256": "a" * 64}}
        actual = {"proof_fixture.snapshot": {"count": 1, "sha256": "b" * 64}}

        summary = _row_inventory_difference_summary(expected, actual)

        self.assertIn("proof_fixture.snapshot:count=2->1", summary)
        self.assertIn("sha256_equal=False", summary)
        self.assertNotIn("a" * 64, summary)
        self.assertNotIn("b" * 64, summary)

    def test_no_owner_profile_options_are_passed_to_pg_restore(self) -> None:
        result = subprocess.CompletedProcess(
            args=["docker"], returncode=0, stdout=b"", stderr=b""
        )
        with patch(
            "scripts.prove_global_postgresql_backup._docker", return_value=result
        ) as docker_call:
            _restore(
                "synthetic-target",
                "synthetic-db",
                b"synthetic-archive",
                case="no_owner_restore",
                restore_options=("--no-owner", "--no-privileges"),
            )

        args = docker_call.call_args.args
        self.assertEqual(
            args[4:9],
            ("-U", "postgres", "--exit-on-error", "--no-owner", "--no-privileges"),
        )
        self.assertEqual(args[-2:], ("--dbname", "synthetic-db"))

    def test_no_owner_diagnostic_exposes_counts_without_role_names(self) -> None:
        source = [
            (
                "proof_fixture",
                "tenant_record",
                "r",
                "p",
                False,
                "private_synthetic_role",
            )
        ]
        restored = [
            (
                "proof_fixture",
                "tenant_record",
                "r",
                "p",
                False,
                "private_synthetic_role",
            )
        ]

        summary = _no_owner_profile_summary(source, restored)

        self.assertIn("source_non_postgres=1", summary)
        self.assertIn("restored_other=1", summary)
        self.assertNotIn("private_synthetic_role", summary)

    def test_inventory_delta_reports_only_sanitized_category_metadata(self) -> None:
        before = {
            "context": "desktop-linux",
            "containers": ["private-container-name"],
            "networks": [],
            "volumes": [],
        }
        after = {
            "context": "desktop-linux",
            "containers": ["private-container-name", "new-container-name"],
            "networks": [],
            "volumes": [],
        }

        summary = _inventory_delta_summary(before, after)

        self.assertIn("containers:before=1,after=2,added=1,removed=0", summary)
        self.assertNotIn("private-container-name", summary)
        self.assertNotIn("new-container-name", summary)

    def test_equivalent_varchar_array_cast_forms_normalize(self) -> None:
        source = (
            "CHECK (((purpose)::text = ANY ((ARRAY["
            "'queued'::character varying, 'owner''s, ready'::character varying"
            "])::text[])))"
        )
        restored = (
            "CHECK (((purpose)::text = ANY (ARRAY["
            "('queued'::character varying)::text, "
            "('owner''s, ready'::character varying)::text])))"
        )

        normalized_source, source_count = _normalize_varchar_text_array_casts(source)
        normalized_restored, restored_count = _normalize_varchar_text_array_casts(
            restored
        )

        self.assertEqual(source_count, 1)
        self.assertEqual(restored_count, 1)
        self.assertEqual(normalized_source, normalized_restored)

    def test_different_literal_values_remain_different(self) -> None:
        source, source_count = _normalize_varchar_text_array_casts(
            "CHECK (state = ANY ((ARRAY['queued'::character varying])::text[]))"
        )
        restored, restored_count = _normalize_varchar_text_array_casts(
            "CHECK (state = ANY (ARRAY[('verified'::character varying)::text]))"
        )

        self.assertEqual(source_count, 1)
        self.assertEqual(restored_count, 1)
        self.assertNotEqual(source, restored)

    def test_different_array_target_type_is_not_normalized(self) -> None:
        definition = "CHECK (state = ANY ((ARRAY['queued'::character varying])::character varying[]))"

        normalized, count = _normalize_varchar_text_array_casts(definition)

        self.assertEqual(count, 0)
        self.assertEqual(normalized, definition)

    def test_array_like_text_inside_sql_string_is_not_normalized(self) -> None:
        definition = "SELECT 'ARRAY[''queued''::character varying]::text[]' AS label"

        normalized, count = _normalize_varchar_text_array_casts(definition)

        self.assertEqual(count, 0)
        self.assertEqual(normalized, definition)

    def test_array_like_text_inside_dollar_quoted_function_is_not_normalized(
        self,
    ) -> None:
        definition = (
            "CREATE FUNCTION proof_fixture.example() RETURNS text "
            "LANGUAGE sql AS $function$ SELECT ARRAY['queued'::character varying]::text[] "
            "$function$"
        )

        normalized, count = _normalize_varchar_text_array_casts(definition)

        self.assertEqual(count, 0)
        self.assertEqual(normalized, definition)

    def test_array_like_text_inside_sql_comment_is_not_normalized(self) -> None:
        definition = "SELECT 1 /* ARRAY['queued'::character varying]::text[] */"

        normalized, count = _normalize_varchar_text_array_casts(definition)

        self.assertEqual(count, 0)
        self.assertEqual(normalized, definition)

    def test_visible_column_reordering_remains_a_schema_difference(self) -> None:
        def column(position: int, name: str) -> tuple[object, ...]:
            return (
                "public",
                "demo",
                position,
                name,
                "bigint",
                "pg_catalog",
                "int8",
                "NO",
                None,
                None,
                64,
                0,
                None,
                "NO",
                None,
                "NEVER",
                "",
            )

        categories = {
            name: []
            for name in (
                "columns",
                "constraints",
                "indexes",
                "views",
                "routines",
                "triggers",
                "policies",
                "types",
            )
        }
        expected = {**categories, "columns": [column(1, "id"), column(2, "name")]}
        actual = {**categories, "columns": [column(2, "id"), column(1, "name")]}

        summary = _schema_catalog_difference_summary(expected, actual)

        self.assertIn("position=1->2", summary)
        self.assertIn("position=2->1", summary)


if __name__ == "__main__":
    unittest.main()
