"""Exercise transitions with mocked host effects, keeping checks in the executor."""

import unittest
from unittest.mock import Mock, patch

from scripts import credit_catalog_0137_execute as release


class CatalogReleaseTests(unittest.TestCase):
    def setUp(self):
        self.runtime = Mock(unsafe=True)
        self.journal = Mock()
        self.manifest = {"product": release.PRODUCT, "images": {"api": "api-image", "web": "web-image"}}
        self.plan = {"schema": release.START, "manifest": release.digest(self.manifest)}
        self.runtime.collect.return_value = (self.plan, {"api": {}, "web": {}}, {})
        self.runtime.schema.side_effect = [release.START, release.FINAL]
        self.runtime.prepare_candidate.side_effect = ["api-id", "web-id"]
        self.runtime.backup.return_value = {
            "snapshot_id": "a" * 64, "archive_sha256": "b" * 64,
            "archive_size_bytes": 12, "validated_at": "2026-12-12T13:00:00Z",
        }

    def publish(self, fingerprint=None):
        return release.publish(self.runtime, self.manifest,
                               fingerprint or release.digest(self.plan), self.journal)

    def test_checks_backup_and_expansion_before_swapping_only_api_and_web(self):
        result = self.publish()
        self.assertEqual(result["schema"], release.FINAL)
        names = [call[0] for call in self.runtime.mock_calls]
        self.assertLess(names.index("backup"), names.index("migrate"))
        self.assertLess(names.index("assert_expanded"), names.index("activate"))
        self.assertEqual([call.args[0] for call in self.runtime.activate.call_args_list], ["api", "web"])

    def test_refuses_unapproved_or_drifted_selection_before_effects(self):
        with self.assertRaisesRegex(release.PublicationRefused, "inventory_changed"):
            self.publish("0" * 64)
        self.runtime.check.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.publish()
        self.journal.begin.assert_not_called()
        self.runtime.prepare_candidate.assert_not_called()

    def test_refuses_wrong_manifest_or_schema_before_staging(self):
        self.manifest["product"] = "0" * 40
        with self.assertRaisesRegex(release.PublicationRefused, "manifest_changed"):
            self.publish()
        self.runtime.schema.side_effect = None
        self.runtime.schema.return_value = release.FINAL
        with self.assertRaisesRegex(release.PublicationRefused, "initial_schema_invalid"):
            self.publish()
        self.runtime.prepare_candidate.assert_not_called()

    def test_refuses_incomplete_backup_before_migration(self):
        self.runtime.backup.return_value["archive_size_bytes"] = 0
        with self.assertRaisesRegex(release.PublicationRefused, "backup_unverified"):
            self.publish()
        self.runtime.migrate.assert_not_called()
        self.runtime.activate.assert_not_called()

    def test_migration_failure_never_reaches_activation(self):
        self.runtime.migrate.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.publish()
        self.runtime.activate.assert_not_called()

    def test_recovery_keeps_0137_and_checks_compatibility_before_restoring(self):
        proof = {"schema": release.FINAL}
        plan = {"product": release.PRODUCT}
        self.runtime.schema.side_effect = None
        self.runtime.schema.return_value = release.FINAL
        self.runtime.recovery_inventory.return_value = (proof, plan, {"api": "api-id"})
        self.runtime.original_images_match.return_value = False
        with self.assertRaises(release.PublicationRefused):
            release.recover(self.runtime, release.digest(proof), self.journal)
        self.runtime.restore.assert_not_called()
        self.runtime.original_images_match.return_value = True
        result = release.recover(self.runtime, release.digest(proof), self.journal)
        self.assertEqual(result["schema"], release.FINAL)
        self.assertEqual([call.args[0] for call in self.runtime.restore.call_args_list], ["api", "web"])
        self.runtime.migrate.assert_not_called()


class RecoveryDispatchTests(unittest.TestCase):
    def test_host_dispatch_uses_approved_recovery_fingerprint(self):
        from scripts import credit_catalog_0137_host as host

        runtime = Mock(unsafe=True)
        proof = {"schema": release.FINAL}
        plan = {"product": release.PRODUCT}
        fingerprint = release.digest(proof)
        runtime.schema.return_value = release.FINAL
        runtime.recovery_inventory.return_value = (proof, plan, {})
        runtime.original_images_match.return_value = True
        journal = Mock()
        request = {
            "operation": "recover", "support_sha": "a" * 40,
            "release": "b" * 64, "approval": fingerprint,
        }
        with patch.dict("sys.modules", {"fcntl": Mock()}), patch.object(host, "read_manifest", return_value={}),                 patch("scripts.owner_wallet_release_journal.ReleaseJournal", return_value=journal):
            result = host.dispatch(request, runtime)
        self.assertEqual(result["status"], "recovered_verified")
        journal.record.assert_any_call("recovery_approved", fingerprint)
        self.assertEqual([call.args[0] for call in runtime.restore.call_args_list], ["api", "web"])
