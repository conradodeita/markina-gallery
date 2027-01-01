import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.embedded_gallery_release_bundle import FILES, digest, seal, verify

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

class ReleaseBundleTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.sha = "a" * 40
        for name in FILES:
            (self.folder / name).write_text(name, encoding="ascii")

    def test_match_binds_all_packages_and_schema(self):
        seal(self.folder, self.sha)
        fingerprint = digest(self.folder / "manifest.json")
        manifest = verify(self.folder, self.sha, fingerprint)
        self.assertEqual(set(manifest["files"]), FILES)
        self.assertEqual(manifest["schema_from"], "20261213_0138")
        self.assertEqual(manifest["schema_to"], "20261230_0139")
        with self.assertRaises(ValueError):
            verify(self.folder, "b" * 40, fingerprint)
        with self.assertRaises(ValueError):
            verify(self.folder, self.sha, "0" * 64)

    def test_changed_nginx_refuses_approval(self):
        seal(self.folder, self.sha)
        fingerprint = digest(self.folder / "manifest.json")
        (self.folder / "nginx.conf").write_text("alteração não aprovada", encoding="utf-8")
        with self.assertRaises(ValueError):
            verify(self.folder, self.sha, fingerprint)

    def test_missing_component_refuses_preparation(self):
        (self.folder / "worker.tar.gz").unlink()
        with self.assertRaises(ValueError):
            seal(self.folder, self.sha)
        self.assertFalse((self.folder / "manifest.json").exists())


class ReleaseWorkflowTest(unittest.TestCase):
    def test_approval_is_manual_and_bound_to_reviewed_main_package(self):
        approval = yaml.safe_load((WORKFLOWS / "embedded-gallery-release-approve.yml").read_text(encoding="utf-8"))
        self.assertEqual(set(approval[True]), {"workflow_dispatch"})
        job = approval["jobs"]["approve"]
        self.assertEqual(job["environment"], "production")
        self.assertEqual(job["permissions"], {"contents": "read", "actions": "read"})
        self.assertIn("refs/heads/main", job["if"])
        self.assertIn("github.run_attempt == '1'", job["if"])
        commands = "\n".join(step.get("run", "") for step in job["steps"])
        self.assertIn('verify_main_ci_evidence.py --sha "$GITHUB_SHA"', commands)
        self.assertIn('.event == "workflow_dispatch"', commands)
        self.assertIn('.head_sha == $sha', commands)
        self.assertIn('--fingerprint "$BUNDLE"', commands)
        self.assertIn('inventory:$inventory', commands)
        self.assertNotIn("ssh ", commands)
        self.assertNotIn("secrets.", str(job))
