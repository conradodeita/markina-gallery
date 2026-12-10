"""Drift diagnostics identify the boundary without exposing private inspect values."""

import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from scripts import tenant_facial_photo_0136_host as host
from scripts import tenant_facial_photo_0136_inventory as inventory
from scripts.tenant_facial_photo_0136_contract import PRODUCT, START, Refusal, digest
from scripts.tenant_facial_photo_0136_contract import prepare_stage as stage_marker
from scripts.tenant_facial_photo_0136_runtime import Runtime
from scripts.test_tenant_facial_photo_0136_inventory import items_fixture


class DiagnosticTests(unittest.TestCase):
    def test_private_arbitrary_phase_is_refused_without_printing_it(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(Refusal, "diagnostic_phase_invalid"):
            stage_marker("PRIVATE=do-not-log")
        self.assertEqual(output.getvalue(), "")

    def test_unchanged_plan_is_silent_and_real_changes_keep_exact_comparison(self):
        plan = {"schema": START, "roles": {"api": {"state": "healthy"}}}
        original = copy.deepcopy(plan)
        output = io.StringIO()
        with redirect_stdout(output):
            inventory.assert_inventory_same(plan, copy.deepcopy(plan), "sampling")
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(plan, original)
        for value in ("state", "configuration", "image"):
            changed = copy.deepcopy(plan)
            changed["roles"]["api"][value] = "private-different-value"
            output = io.StringIO()
            with redirect_stdout(output), self.assertRaisesRegex(Refusal, "inventory_changed"):
                inventory.assert_inventory_same(plan, changed, "revalidation")
            self.assertEqual(json.loads(output.getvalue())["changed_fields"], ["roles.api." + value])
            self.assertNotIn("private-different-value", output.getvalue())

    def test_sampling_drift_reports_peer_field_but_not_configuration_values(self):
        from scripts import owner_wallet_release_stage as stage
        from scripts import web_only_release_host as web

        first = items_fixture()
        later = copy.deepcopy(first)
        worker = inventory.selected_runtime(later)["face-search-worker"]
        worker["Config"]["Env"].append("SECRET=do-not-emit")
        output = io.StringIO()
        with patch.object(web, "containers", side_effect=[first, later]), patch.object(web, "http_health"), \
                patch.object(inventory, "verify_web_base"), \
                patch.object(stage, "docker", side_effect=[START.encode(), b'{"jobs":{},"tenant_waiters":0}',
                                                          START.encode()]), \
                redirect_stdout(output), self.assertRaisesRegex(Refusal, "inventory_changed"):
            inventory.collect()
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["inventory_check"], "sampling")
        self.assertIn("peers", rows[0]["changed_fields"])
        self.assertEqual(rows[0]["peer_changes"], [{"container": worker["Id"], "fields": ["configuration"]}])
        self.assertNotIn("SECRET", output.getvalue())
        self.assertNotIn("synthetic-do-not-print", output.getvalue())

    def test_runtime_revalidation_distinguishes_plan_change_from_sampling(self):
        runtime = Runtime.__new__(Runtime)
        runtime.manifest = None
        baseline = {"schema": START, "peers": digest({}), "private-unexpected-key": "never-print"}
        current = baseline | {"peers": digest({"changed": True}), "private-unexpected-key": "never-print-either"}
        runtime.collect = Mock(return_value=(current, {}, {}))
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(Refusal, "inventory_changed"):
            runtime.revalidate(baseline)
        result = json.loads(output.getvalue())
        self.assertEqual(result["inventory_check"], "revalidation")
        self.assertEqual(result["changed_fields"], ["peers", "unclassified"])
        self.assertNotIn("private-unexpected-key", output.getvalue())
        self.assertNotIn("never-print", output.getvalue())

    def test_prepare_refusal_reports_initial_stage_and_does_not_reach_build(self):
        from scripts import login_photo_release_execute as previous

        runtime = Mock()
        runtime.collect.side_effect = Refusal("tenant_facial_photo_0136_inventory_changed")
        output = io.StringIO()
        with patch.object(host, "read_manifest", return_value=None), \
                patch.object(host, "build_native") as build, patch.object(previous, "ensure_root") as directory, \
                redirect_stdout(output), self.assertRaises(Refusal):
            host.dispatch({"operation": "prepare", "support_sha": PRODUCT, "approval": "a" * 64}, runtime)
        build.assert_not_called()
        directory.assert_not_called()
        self.assertEqual(json.loads(output.getvalue()), {"prepare_stage": "inventory_before_build"})

    def test_post_build_refusal_reports_phase_and_does_not_write_manifest(self):
        from scripts import login_photo_release_execute as previous
        from scripts import nginx_compose_provenance as files

        runtime = Mock()
        plan = {"schema": START}
        runtime.collect.return_value = plan, {}, {"disk_free_bytes": 16 * 1024 ** 3}
        runtime.revalidate.side_effect = Refusal("tenant_facial_photo_0136_inventory_changed")
        output = io.StringIO()
        with patch.object(host, "read_manifest", return_value=None), \
                patch.object(host, "build_native", return_value={}) as build, \
                patch.object(previous, "ensure_root") as directory, patch.object(files, "private_write") as write, \
                redirect_stdout(output), self.assertRaises(Refusal):
            host.dispatch({"operation": "prepare", "support_sha": PRODUCT, "approval": digest(plan)}, runtime)
        build.assert_called_once()
        directory.assert_not_called()
        write.assert_not_called()
        self.assertEqual([json.loads(line)["prepare_stage"] for line in output.getvalue().splitlines()],
                         ["inventory_before_build", "inventory_approved", "inventory_after_build"])


if __name__ == "__main__":
    unittest.main()
