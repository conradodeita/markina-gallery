"""The approved operation cannot be widened by CI, dispatch or owner-review drift."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import tenant_facial_photo_0136_approval as approval
from scripts.tenant_facial_photo_0136_contract import PRODUCT, Refusal


def request(operation="inventory"):
    return {"support_sha": PRODUCT, "run_id": 321, "token": "synthetic-token",
            "operation": operation, "release": "none", "approval": "none"}


class ApprovalTests(unittest.TestCase):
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
               "run_attempt": 1, "status": "in_progress", "display_title": "Tenant facial photo 0136 inventory none none"}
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

    def test_workflow_has_no_automatic_trigger_and_keeps_shared_serialization(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / approval.WORKFLOW).read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", source)
        for forbidden in ("  push:", "  pull_request:", "cancel-in-progress: true", "pull_request_target"):
            self.assertNotIn(forbidden, source)
        for guard in ("environment: production", "group: global-postgresql-publication",
                      "verify_main_ci_evidence.py", "verify_source", "tenant_facial_photo_0136_bootstrap.py",
                      "StrictHostKeyChecking=yes", "persist-credentials: false"):
            self.assertIn(guard, source)


if __name__ == "__main__":
    unittest.main()
