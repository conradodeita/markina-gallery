"""The approved operation cannot be widened by CI, dispatch or owner-review drift."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import credit_catalog_0137_approval as approval
from scripts import credit_catalog_0137_contract as contract
from scripts.credit_catalog_0137_contract import PRODUCT, Refusal


def request(operation="inventory"):
    return {"support_sha": PRODUCT, "run_id": 321, "token": "synthetic-token",
            "operation": operation, "release": "none", "approval": "none"}


class ApprovalTests(unittest.TestCase):
    def test_protected_host_loads_reviewed_modules_without_application_dependencies(self):
        program = r"""
import io
import sys
from pathlib import Path
from unittest.mock import patch

from scripts import credit_catalog_0137_bootstrap as bootstrap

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
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c", program],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, timeout=20, check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "status": "refused",
            "error": "credit_catalog_0137_input_invalid",
        })

    def test_mutation_requires_matching_inventory_and_recovery_own_fingerprint(self):
        approval.validate_request(request(), PRODUCT)
        for operation in ("prepare", "publish", "recover"):
            with self.assertRaisesRegex(Refusal, "operation_approval_invalid"):
                approval.validate_request(request(operation), PRODUCT)
        good = request("prepare") | {"release": "a" * 64, "approval": "a" * 64}
        approval.validate_request(good, PRODUCT)
        approval.validate_request(good | {"operation": "recover", "approval": "b" * 64}, PRODUCT)
        with self.assertRaises(Refusal):
            approval.validate_request(good | {"operation": "recover"}, PRODUCT)

    def test_exact_run_ci_and_owner_review_are_required(self):
        selected = request()
        run = {"head_sha": PRODUCT, "head_branch": "main", "head_repository": {"full_name":
               "conradodeita/markina-gallery"}, "path": approval.WORKFLOW, "event": "workflow_dispatch",
               "run_attempt": 1, "status": "in_progress", "display_title": "Credit catalog 0137 inventory none none"}
        for alteration in ({}, {"event": "push"}, {"run_attempt": 2}, {"head_sha": "b" * 40}):
            authorizer = approval.Approval(selected)
            with patch.object(authorizer, "get", side_effect=lambda path, change=alteration: {"sha": PRODUCT}
                              if path == "/commits/main" else run | change), \
                    patch.object(authorizer._ci, "verify_remote") as ci, \
                    patch.object(approval, "verify_source") as source, \
                    patch.object(authorizer, "_review") as owner:
                if alteration:
                    with self.assertRaisesRegex(Refusal, "workflow_run_invalid"):
                        authorizer.validate()
                    owner.assert_not_called()
                else:
                    authorizer.validate()
                    ci.assert_called_once_with(PRODUCT, "synthetic-token")
                    source.assert_called_once_with(PRODUCT)
                    owner.assert_called_once_with(321, "production")
                    owner.side_effect = ValueError("review unavailable")
                    with self.assertRaises(ValueError):
                        authorizer.validate()
                    self.assertFalse(authorizer._validated)

    def test_publish_refuses_missing_reviewed_compatibility_before_effects(self):
        selected = request("publish") | {"release": "a" * 64, "approval": "a" * 64}
        authorizer = approval.Approval(selected)
        with patch.object(authorizer._ci, "verify_remote"), patch.object(approval, "verify_source"), \
                patch.object(approval, "verify_compatibility", side_effect=Refusal("compatibility_missing")), \
                patch.object(authorizer, "_review") as owner, \
                self.assertRaisesRegex(Refusal, "compatibility_missing"):
            authorizer.validate()
        owner.assert_not_called()

    def test_compatibility_evidence_must_match_exact_catalog_and_images(self):
        reviewed = {
            "product": PRODUCT,
            "baseline_images": {"api": contract.API_IMAGE, "web": contract.WEB_IMAGE},
            "ci_run": 321,
            "checks": {
                "previous_api_with_expanded_schema": True,
                "previous_workers_with_expanded_schema": True,
                "candidate_api_with_expanded_schema": True,
                "candidate_web_with_candidate_api": True,
            },
        }
        with patch.object(contract, "git", return_value=json.dumps(reviewed).encode()):
            contract.verify_compatibility(PRODUCT)
        reviewed["baseline_images"]["web"] = "different"
        with patch.object(contract, "git", return_value=json.dumps(reviewed).encode()), \
                self.assertRaisesRegex(Refusal, "compatibility_evidence_invalid"):
            contract.verify_compatibility(PRODUCT)

    def test_workflow_has_no_automatic_trigger_and_keeps_shared_serialization(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / approval.WORKFLOW).read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", source)
        for forbidden in ("  push:", "  pull_request:", "cancel-in-progress: true", "pull_request_target"):
            self.assertNotIn(forbidden, source)
        for guard in ("environment: production", "group: global-postgresql-publication",
                      "verify_main_ci_evidence.py", "verify_source", "credit_catalog_0137_bootstrap.py",
                      "StrictHostKeyChecking=yes", "persist-credentials: false"):
            self.assertIn(guard, source)


if __name__ == "__main__":
    unittest.main()
