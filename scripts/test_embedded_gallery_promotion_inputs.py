import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.embedded_gallery_promotion_inputs import (
    CHECKS,
    REPOSITORY,
    ROLES,
    RUN_ARTIFACTS,
    review_provenance,
    validated_inputs,
    verify_reversal_evidence,
)
from scripts.embedded_gallery_release_bundle import FILES, FROM, TO, digest, seal


class PromotionInputsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.sha = "a" * 40
        for name in FILES:
            (self.folder / name).write_text(name, encoding="ascii")
        seal(self.folder, self.sha)
        inventory = {
            "schema": FROM,
            "services": {
                name: {"image": "sha256:" + str(index) * 64}
                for index, name in enumerate(ROLES.values(), 1)
            },
        }
        fingerprint = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
        self.report = {"collector_sha": self.sha, "fingerprint": fingerprint, "inventory": inventory}
        self.receipt = {
            "state": "package_approved", "sha": self.sha, "inventory": fingerprint,
            "bundle": digest(self.folder / "manifest.json"),
        }
        self.receipt.update(preparation="1", approval="3")
        self.report["run"] = "2"

    def validate(self):
        return validated_inputs(self.receipt, self.report, self.folder, self.sha)

    def test_binds_previous_images_to_observed_inventory(self):
        inputs = self.validate()
        self.assertEqual(inputs["schema_to"], TO)
        self.assertEqual(inputs["previous_images"]["api"], "sha256:" + "1" * 64)
        self.assertEqual(set(inputs["previous_images"]), set(ROLES))

    def test_refuses_inventory_edited_after_receipt(self):
        self.report["inventory"]["schema"] = TO
        with self.assertRaisesRegex(ValueError, "^inventory_fingerprint$"):
            self.validate()

    def test_refuses_wrong_receipt_sha(self):
        self.receipt["sha"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "^approval_sha$"):
            self.validate()

    def test_refuses_reversal_test_with_substitute_worker_image(self):
        inputs = self.validate()
        evidence = {"inventory_fingerprint": inputs["inventory_fingerprint"], "schema": TO,
                    "images": dict(inputs["previous_images"]), "checks": dict.fromkeys(CHECKS, True)}
        verify_reversal_evidence(inputs, evidence)
        evidence["images"]["worker"] = "sha256:" + "f" * 64
        with self.assertRaisesRegex(ValueError, "^reversal_image_ids$"):
            verify_reversal_evidence(inputs, evidence)

    def provenance_response(self, path, *, expired=False, branch="main"):
        if path.endswith("git/ref/heads/main"):
            return {"object": {"sha": self.sha}}
        run_id = path.split("/runs/", 1)[1].split("/", 1)[0]
        stage = {"1": "prepare", "2": "inventory", "3": "approve"}[run_id]
        if "/artifacts?" in path:
            return {"total_count": 1, "artifacts": [{
                "name": RUN_ARTIFACTS[stage], "expired": expired,
                "digest": "sha256:" + "d" * 64, "id": int(run_id),
            }]}
        return {
            "id": int(run_id), "head_sha": self.sha, "head_branch": branch,
            "head_repository": {"full_name": REPOSITORY}, "event": "workflow_dispatch",
            "run_attempt": 1, "status": "completed", "conclusion": "success",
            "path": f".github/workflows/embedded-gallery-release-{stage}.yml",
        }

    def test_accepts_three_exact_runs(self):
        result = review_provenance(self.receipt, self.report, self.sha, self.provenance_response)
        self.assertEqual(result["inventory"]["run"], "2")
        self.assertEqual(set(result), set(RUN_ARTIFACTS))

    def test_refuses_branch_and_expired_artifacts(self):
        with self.assertRaisesRegex(ValueError, "^run_provenance$"):
            review_provenance(self.receipt, self.report, self.sha,
                              lambda path: self.provenance_response(path, branch="other"))
        with self.assertRaisesRegex(ValueError, "^artifact_provenance$"):
            review_provenance(self.receipt, self.report, self.sha,
                              lambda path: self.provenance_response(path, expired=True))
