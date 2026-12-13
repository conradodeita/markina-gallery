"""Tests for the protected release state transitions, without host effects."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.tenant_signup_0138_contract import (
    BASE_IMAGES,
    FINAL,
    PRODUCT,
    START,
    Refusal,
    digest,
    validate_request,
)
from scripts.tenant_signup_0138_execute import publish, recover
from scripts.tenant_signup_0138_runtime import Runtime, _flags_closed, verify_http

SUPPORT = "f" * 40
RELEASE = "b" * 64
RECOVERY = "c" * 64


class ApprovalTests(unittest.TestCase):
    def test_exact_operation_and_fingerprint_contract(self):
        request = {"support_sha": SUPPORT, "run_id": 1, "token": "synthetic",
                   "operation": "bind-owner-host", "release": RELEASE, "approval": RELEASE}
        validate_request(request, SUPPORT)
        for changes in (
            {"release": RECOVERY}, {"support_sha": "e" * 40}, {"approval": "none"},
            {"operation": "unknown"}, {"run_id": True}, {"command": "unexpected"},
        ):
            with self.subTest(changes=changes), self.assertRaises(Refusal):
                validate_request(request | changes, SUPPORT)
        validate_request(request | {"operation": "binding-inventory", "release": "none", "approval": "none"}, SUPPORT)

    def test_runtime_refuses_signup_flags_or_a_different_origin(self):
        before = ["APP_ENV=production", "PUBLIC_APP_ORIGIN=https://markina.pickyourpic.com.br"]
        _flags_closed({"Config": {"Env": before}})
        for env in (before + ["PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED=true"],
                    before + ["PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED=true"],
                    before[:1] + ["PUBLIC_APP_ORIGIN=https://unrelated.pickyourpic.com.br"]):
            with self.assertRaisesRegex(Refusal, "runtime_signup_configuration_changed"):
                _flags_closed({"Config": {"Env": env}})


class HealthTests(unittest.TestCase):
    url = "http://127.0.0.1:8080/api/health"

    def test_health_confirmation_survives_a_transient_timeout(self):
        response = Mock(status=200)
        response.geturl.return_value = self.url
        context = Mock()
        context.__enter__ = Mock(return_value=response)
        context.__exit__ = Mock(return_value=False)
        with patch("scripts.tenant_signup_0138_runtime.time.monotonic", return_value=0), \
                patch("scripts.tenant_signup_0138_runtime.time.sleep"), \
                patch("scripts.tenant_signup_0138_runtime.urlopen", side_effect=[TimeoutError(), context]) as probe:
            verify_http(self.url, 200, 15, "local_api")
        self.assertEqual(probe.call_count, 2)

    def test_health_deadline_and_signup_mismatch_are_refused(self):
        with patch("scripts.tenant_signup_0138_runtime.time.monotonic", return_value=15), \
                self.assertRaisesRegex(Refusal, "probe_timeout_local_api"):
            verify_http(self.url, 200, 15, "local_api")
        denied = HTTPError(self.url, 403, "Forbidden", {}, None)
        with patch("scripts.tenant_signup_0138_runtime.time.monotonic", return_value=0), \
                patch("scripts.tenant_signup_0138_runtime.urlopen", side_effect=denied) as probe, \
                self.assertRaisesRegex(Refusal, "probe_unexpected_signup"):
            verify_http(self.url, 404, 15, "signup", exact=True)
        probe.assert_called_once()


class ResumeProvenanceTests(unittest.TestCase):
    def test_only_completed_recovery_can_attest_the_original_expansion(self):
        manifest = {"fixture": "manifest"}
        runtime = Runtime(Mock(), SUPPORT)
        runtime.manifest = manifest
        prior_plan = {"product": PRODUCT, "schema": START, "manifest": digest(manifest)}
        release = digest(prior_plan)
        recovery = {"status": "recovered_verified", "product": PRODUCT, "schema": FINAL}
        with TemporaryDirectory() as directory:
            runtime.directory = Path(directory)
            journal = ReleaseJournal(runtime.directory, release)
            journal.begin(prior_plan)
            journal.record("migration_verified", {"schema": FINAL})
            journal.record("backup_verified", {"snapshot_id": RELEASE, "archive_sha256": RECOVERY,
                                               "archive_size_bytes": 1, "validated_at": "2026-12-13T00:00:00Z"})
            with self.assertRaisesRegex(Refusal, "previous_expansion_unverified"):
                runtime.verified_expansion(release)
            journal.record("recovered_verified", recovery)
            provenance, observed = runtime.verified_expansion(release)
            self.assertEqual(provenance, {"release": release, "journal": digest(journal.read())})
            self.assertEqual(observed, prior_plan)
            runtime.manifest = {"fixture": "different"}
            with self.assertRaisesRegex(Refusal, "previous_expansion_unverified"):
                runtime.verified_expansion(release)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.runtime = Mock(spec=Runtime)
        self.journal = Mock()
        self.manifest = {"synthetic": True}
        self.runtime.manifest = self.manifest
        self.roles = {role: {"image": image} for role, image in BASE_IMAGES.items()}
        self.plan = {"product": PRODUCT, "schema": START, "manifest": digest(self.manifest),
                     "roles": self.roles}
        self.runtime.collect.return_value = self.plan, self.roles, {}
        self.runtime.prepare_candidate.side_effect = ("new-api", "new-web")
        self.runtime.backup.return_value = {
            "snapshot_id": RELEASE, "archive_sha256": RECOVERY, "archive_size_bytes": 1,
            "validated_at": "2026-12-13T00:00:00Z",
        }

    def test_publication_orders_backup_drain_ddl_api_web_and_resume(self):
        result = publish(self.runtime, self.manifest, digest(self.plan), self.journal)
        calls = [step[0] for step in self.runtime.mock_calls]
        required_order = [
            "require_exact_image_evidence", "prepare_candidate", "backup", "drain_writers", "assert_drained",
            "migrate", "assert_signup_closed", "activate", "verify_live", "resume_workers",
        ]
        steps = [calls.index(name) for name in required_order]
        self.assertEqual(steps, sorted(steps))
        self.assertEqual([call.args[0] for call in self.runtime.activate.call_args_list], ["api", "web"])
        self.assertEqual(self.runtime.verify_live.call_count, 2)
        self.assertEqual(result["schema"], FINAL)

    def test_resume_requires_approved_expanded_plan_and_never_runs_ddl(self):
        plan = self.plan | {"schema": FINAL, "resume": {"release": RELEASE, "journal": RECOVERY}}
        self.runtime.collect_resume.return_value = plan, self.roles, {}
        with self.assertRaisesRegex(Refusal, "release_inventory_changed"):
            publish(self.runtime, self.manifest, digest(self.plan), self.journal, previous_release=RELEASE)
        self.runtime.prepare_candidate.assert_not_called()
        self.journal.begin.assert_not_called()
        result = publish(self.runtime, self.manifest, digest(plan), self.journal, previous_release=RELEASE)
        self.assertEqual(result["schema"], FINAL)
        self.runtime.backup.assert_called_once()
        self.runtime.migrate.assert_not_called()
        self.runtime.resume_workers.assert_called_once()

    def test_invalid_fingerprint_or_compatibility_never_stages_containers(self):
        with self.assertRaisesRegex(Refusal, "release_inventory_changed"):
            publish(self.runtime, self.manifest, RELEASE, self.journal)
        self.runtime.require_exact_image_evidence.side_effect = Refusal("proof_missing")
        with self.assertRaisesRegex(Refusal, "proof_missing"):
            publish(self.runtime, self.manifest, digest(self.plan), self.journal)
        self.runtime.prepare_candidate.assert_not_called()
        self.journal.begin.assert_not_called()

    def test_unverified_backup_stops_before_draining_writers(self):
        self.runtime.backup.return_value = None
        with self.assertRaisesRegex(Refusal, "backup_unverified"):
            publish(self.runtime, self.manifest, digest(self.plan), self.journal)
        self.runtime.drain_writers.assert_not_called()

    def test_writer_still_active_stops_before_ddl(self):
        self.runtime.assert_drained.side_effect = Refusal("writers_still_active")
        with self.assertRaisesRegex(Refusal, "writers_still_active"):
            publish(self.runtime, self.manifest, digest(self.plan), self.journal)
        self.runtime.migrate.assert_not_called()

    def test_recovery_requires_new_inventory_and_keeps_expanded_schema(self):
        proof = {"schema": FINAL}
        self.runtime.schema.return_value = FINAL
        self.runtime.original_images_match.return_value = True
        self.runtime.recovery_inventory.return_value = proof, self.plan, {"api": "new-api"}
        with self.assertRaisesRegex(Refusal, "recovery_inventory_changed"):
            recover(self.runtime, RELEASE, self.journal)
        self.runtime.restore.assert_not_called()
        result = recover(self.runtime, digest(proof), self.journal)
        self.runtime.require_exact_image_evidence.assert_called_once()
        self.runtime.assert_signup_closed.assert_called_once()
        self.runtime.verify_live.assert_called_once_with(self.plan, FINAL)
        self.runtime.migrate.assert_not_called()
        self.assertEqual(result["schema"], FINAL)
