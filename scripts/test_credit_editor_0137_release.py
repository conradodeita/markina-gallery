"""Synthetic release and rollback gates for the credit editor on 0137."""

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import credit_editor_0137_contract as contract
from scripts import credit_editor_0137_execute as release
from scripts import credit_editor_0137_host as host
from scripts.credit_editor_0137_runtime import Runtime


def manifest_fixture():
    return {
        "profile": contract.PROFILE,
        "product": contract.PRODUCT,
        "builder": "a" * 64,
        "images": {
            "api": {"base": contract.BASE_IMAGES["api"], "image": "sha256:" + "5" * 64, "proof": "7" * 64},
            "web": {"base": contract.BASE_IMAGES["web"], "image": "sha256:" + "6" * 64, "proof": "8" * 64},
        },
    }


class ContractTests(unittest.TestCase):
    def test_support_cannot_change_product_or_include_a_new_migration(self):
        for later in (b"backend/migrations/versions/later.py", b"frontend/next.config.mjs"):
            with (
                self.subTest(later=later),
                patch.object(contract, "git", side_effect=[b"", "\n".join(sorted(contract.PRODUCT_PATHS)).encode(), later]),
                self.assertRaisesRegex(contract.Refusal, "support_changed_product"),
            ):
                contract.verify_source(contract.PRODUCT)

    def test_manifest_rejects_previous_expansion_image_as_candidate(self):
        manifest = manifest_fixture()
        self.assertEqual(contract.validate_manifest(manifest), manifest)
        manifest["images"]["api"]["image"] = contract.BASE_IMAGES["api"]
        with self.assertRaisesRegex(contract.Refusal, "image_manifest_invalid"):
            contract.validate_manifest(manifest)

    def test_manifest_bound_arm64_proof_requires_exact_checks(self):
        manifest = manifest_fixture()
        evidence = {
            "product": contract.PRODUCT, "schema": contract.FINAL, "architecture": "arm64",
            "manifest": contract.digest(manifest),
            "receipt_sha256": "e" * 64, "checks": dict.fromkeys(contract.PROOF_CHECKS, True),
        }
        contract.validate_evidence(evidence, manifest)
        for patch_values in ({"manifest": "0" * 64}, {"schema": "20261209_0136"}, {"architecture": "amd64"},
                             {"checks": dict.fromkeys(contract.PROOF_CHECKS, 1)}):
            with self.subTest(patch_values=patch_values), self.assertRaises(contract.Refusal):
                contract.validate_evidence({**evidence, **patch_values}, manifest)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.runtime = Mock(spec=Runtime)
        self.runtime.schema.return_value = contract.FINAL
        self.runtime.prepare_candidate.side_effect = ("new-api", "new-web")
        self.manifest = manifest_fixture()
        self.plan = {"schema": contract.FINAL, "product": contract.PRODUCT,
                     "manifest": contract.digest(self.manifest)}
        self.runtime.collect.return_value = (self.plan, {"api": {}, "web": {}}, {})
        self.journal = Mock()
        self.journal.fingerprint = contract.digest(self.plan)

    def publish(self, fingerprint=None):
        return release.publish(self.runtime, self.manifest, fingerprint or self.journal.fingerprint, self.journal)

    def test_publish_checks_api_health_before_exposing_web(self):
        calls = Mock()
        calls.attach_mock(self.runtime, "runtime")
        calls.attach_mock(self.journal, "journal")
        self.assertEqual(self.publish()["status"], "published_verified")
        labels = [(call[0], call.args[0] if call.args else None) for call in calls.mock_calls]
        self.assertLess(labels.index(("runtime.assert_active", "api")), labels.index(("journal.record", "web_exposure_intent")))
        self.assertLess(labels.index(("journal.record", "web_exposure_intent")), labels.index(("runtime.activate", "web")))
        self.runtime.migrate.assert_not_called()
        self.runtime.backup.assert_not_called()

    def test_invalid_fingerprint_or_schema_has_no_effects(self):
        with self.assertRaisesRegex(contract.Refusal, "inventory_changed"):
            self.publish("0" * 64)
        self.runtime.schema.return_value = "20261209_0136"
        with self.assertRaisesRegex(contract.Refusal, "schema_changed"):
            self.publish()
        self.journal.begin.assert_not_called()
        self.runtime.prepare_candidate.assert_not_called()

    def test_api_health_failure_stops_before_exposure(self):
        self.runtime.assert_active.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.publish()
        self.assertEqual([call.args[0] for call in self.runtime.activate.call_args_list], ["api"])
        self.journal.record.assert_not_called()

    def test_recovery_after_exposure_keeps_compatible_api(self):
        proof = {"schema": contract.FINAL, "keep_compatible_api": True}
        self.runtime.recovery_inventory.return_value = (proof, self.plan, {"api": "new-api", "web": "new-web"})
        result = release.recover(self.runtime, contract.digest(proof), self.journal)
        self.assertTrue(result["compatible_api_retained"])
        self.runtime.restore.assert_called_once_with("web", self.plan, "new-web", self.journal)
        self.runtime.assert_active.assert_called_with("api", "new-api", self.plan, self.journal.fingerprint)

    def test_refuses_web_recovery_if_compatible_api_is_absent(self):
        proof = {"schema": contract.FINAL, "keep_compatible_api": True}
        self.runtime.recovery_inventory.return_value = (proof, self.plan, {"web": "new-web"})
        with self.assertRaisesRegex(contract.Refusal, "compatible_api_missing"):
            release.recover(self.runtime, contract.digest(proof), self.journal)
        self.runtime.restore.assert_not_called()

    def test_recovery_before_exposure_restores_web_then_api(self):
        proof = {"schema": contract.FINAL, "keep_compatible_api": False}
        self.runtime.recovery_inventory.return_value = (proof, self.plan, {"api": "new-api"})
        result = release.recover(self.runtime, contract.digest(proof), self.journal)
        self.assertFalse(result["compatible_api_retained"])
        self.assertEqual([call.args[0] for call in self.runtime.restore.call_args_list], ["web", "api"])

    def test_icon_added_while_stopping_api_blocks_original_restart(self):
        runtime = Mock()
        runtime.verify_candidate.return_value = {"State": {"Running": True}}
        runtime.legacy_compatible.return_value = False
        with patch("scripts.credit_catalog_0137_runtime.Runtime.restore") as original:
            with self.assertRaisesRegex(contract.Refusal, "legacy_api_recovery_blocked"):
                Runtime.restore(runtime, "api", self.plan, "new-api", self.journal)
            original.assert_not_called()
        runtime.stop_candidate.assert_called_once()
        runtime.resume_candidate.assert_called_once_with("api", "new-api", self.plan, self.journal)

    def test_recovery_inventory_marks_exposure_even_before_first_write(self):
        runtime = Mock()
        with self.subTest("no web activation"):
            runtime.legacy_compatible.return_value = True
            _, _, proof = Runtime.recovery_prerequisites(runtime, self.journal, [], self.plan, {}, contract.FINAL)
            self.assertFalse(proof["keep_compatible_api"])
        with self.subTest("web may already have served a request"):
            runtime.legacy_compatible.reset_mock()
            _, _, proof = Runtime.recovery_prerequisites(
                runtime, self.journal, [{"event": "web_exposure_intent"}], self.plan, {}, contract.FINAL,
            )
            self.assertTrue(proof["keep_compatible_api"])
            runtime.legacy_compatible.assert_not_called()


class ApprovalTests(unittest.TestCase):
    def test_pinned_loader_reaches_editor_entry_without_application_dependencies(self):
        program = r"""
import io
import sys
from pathlib import Path
from unittest.mock import patch

from scripts import credit_editor_0137_bootstrap as bootstrap

support = "a" * 40

def read(*args):
    if args[0] == "remote":
        return b"https://github.com/conradodeita/markina-gallery.git"
    if args[0] == "ls-remote":
        return f"{support}\trefs/heads/main\n".encode()
    return Path(args[2].split(":", 1)[1]).read_bytes()

with patch.object(bootstrap, "git", side_effect=read), \
        patch.object(bootstrap.os, "geteuid", return_value=0, create=True), \
        patch.object(bootstrap.os, "getegid", return_value=0, create=True), \
        patch.object(bootstrap.socket, "gethostname", return_value="clearbudget-vnic"), \
        patch.object(sys, "argv", ["bootstrap", support]), \
        patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(b""))):
    raise SystemExit(bootstrap.main())
"""
        result = subprocess.run([sys.executable, "-B", "-S", "-c", program],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=20, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "status": "refused", "error": "credit_editor_0137_input_invalid",
        })

    def test_protected_entry_is_manual_main_with_production_review(self):
        workflow = (Path(__file__).resolve().parents[1] / host.WORKFLOW).read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("  push:", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn("environment: production", workflow)
        self.assertIn("group: global-postgresql-publication", workflow)

    def test_missing_receipt_blocks_publish_before_host_effects(self):
        runtime = Mock()
        request = {"operation": "publish", "support_sha": "1" * 40, "release": "2" * 64, "approval": "2" * 64}
        with patch.dict("sys.modules", {"fcntl": Mock()}), patch(
            "scripts.owner_wallet_release_journal.ReleaseJournal"
        ), patch.object(
            host, "read_manifest", return_value=copy.deepcopy(manifest_fixture())
        ), patch.object(host, "verify_evidence", side_effect=contract.Refusal("missing")), patch.object(
            host, "publish"
        ) as publish:
            with self.assertRaisesRegex(contract.Refusal, "missing"):
                host.dispatch(request, runtime)
            publish.assert_not_called()

    def test_repeated_publication_uses_existing_journal_and_never_swaps_again(self):
        runtime = Mock(spec=Runtime)
        request = {"operation": "publish", "support_sha": "1" * 40, "release": "2" * 64, "approval": "2" * 64}
        journal = Mock()
        journal.path.exists.return_value = True
        receipt = {"status": "published_verified"}
        runtime.verify_published.return_value = receipt
        with (
            patch.dict("sys.modules", {"fcntl": Mock()}),
            patch("scripts.owner_wallet_release_journal.ReleaseJournal", return_value=journal),
            patch.object(host, "read_manifest", return_value=manifest_fixture()),
            patch.object(host, "verify_evidence"),
            patch.object(host, "publish") as publish,
        ):
            self.assertEqual(host.dispatch(request, runtime), receipt)
            runtime.verify_published.assert_called_once_with(journal)
            publish.assert_not_called()
