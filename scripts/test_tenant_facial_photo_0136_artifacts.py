"""Untrusted image/runtime inputs must preserve the approved execution environment."""

import base64
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts import tenant_facial_photo_0136_artifacts as artifacts
from scripts import tenant_facial_photo_0136_contract as contract


def api_proof():
    sources = {path: contract.git("show", contract.BASE + ":backend/" + path)
               for path in contract.API_MODULES[:2]}
    before = {"modules": {p: hashlib.sha256(b).hexdigest() for p, b in sources.items()},
              "metadata": {p: [0o644, 0, 0] for p in sources}, "packages": [["opencv", "fixed"]],
              "models": {"yunet": "fixed"},
              "sources": {p: base64.b64encode(b).decode() for p, b in sources.items()}}
    before["modules"]["app/facial/search_worker.py"] = "effective-source-hash"
    before["metadata"]["app/facial/search_worker.py"] = [0o644, 0, 0]
    after = copy.deepcopy(before)
    for path, body in contract.reviewed_sources().items():
        after["modules"][path] = hashlib.sha256(body).hexdigest()
        after["metadata"][path] = [0o644, 0, 0]
        after["sources"][path] = base64.b64encode(body).decode()
    return before, after


class ArtifactTests(unittest.TestCase):
    def test_partial_prepare_observes_only_exact_tags_and_never_adopts_or_mutates(self):
        calls = []

        def run(*args):
            calls.append(args)
            return ("sha256:" + "a" * 64).encode() if len(calls) == 1 else b""

        self.assertEqual(artifacts.prepared_images(run, contract.PRODUCT), {
            "api": {"current": {"present": True, "image": "sha256:" + "a" * 64}, "legacy": {"present": False}},
            "web": {"current": {"present": False}, "legacy": {"present": False}}})
        self.assertEqual([call[-1] for call in calls], ["reference=" + tag for role in ("api", "web") for tag in (
            f"pyp-facial-photo-0136-{role}:{contract.PRODUCT}-{contract.PRODUCT}",
            f"pyp-facial-photo-0136-{role}:{contract.PRODUCT}")])
        self.assertTrue(all(call[:4] == ("image", "ls", "--no-trunc", "--quiet") for call in calls))
        with self.assertRaisesRegex(contract.Refusal, "prepared_tag_inventory_invalid"):
            artifacts.prepared_images(lambda *args: b"private-invalid-image", contract.PRODUCT)
        with self.assertRaisesRegex(OSError, "daemon unavailable"):
            artifacts.prepared_images(lambda *args: (_ for _ in ()).throw(OSError("daemon unavailable")), contract.PRODUCT)

    def test_web_compilation_is_bounded_and_has_only_its_own_build_directory(self):
        calls = []
        with tempfile.TemporaryDirectory() as private:
            source = Path(private)

            def run(*args, **kwargs):
                calls.append((args, kwargs))
                (source / ".next/standalone").mkdir(parents=True)
                (source / ".next/standalone/server.js").write_text("synthetic")
                (source / ".next/static").mkdir()

            artifacts.compile_web(run, "sha256:" + "a" * 64, source, contract.PRODUCT)
        command = calls[0][0]
        self.assertEqual(command[command.index("--cpus") + 1], "1")
        self.assertEqual(command[command.index("--memory") + 1], "2g")
        self.assertIn("--read-only", command)
        self.assertNotIn("--publish", command)
        self.assertIn("npm ci --include=dev && npm run build", command)
        self.assertEqual(command.count("--mount"), 1)

    def test_api_overlay_only_preserves_packages_models_and_other_sources(self):
        before, after = api_proof()
        self.assertEqual(len(artifacts.prove_runtime("api", before, after)), 64)
        for key, value in (("packages", [["opencv", "changed"]]), ("models", {}),
                           ("modules", {k: v for k, v in after["modules"].items()
                                        if k != "app/facial/search_worker.py"})):
            with self.subTest(key=key), self.assertRaisesRegex(contract.Refusal, "runtime_changed"):
                artifacts.prove_runtime("api", before, after | {key: value})

    def test_metadata_drift_is_rejected(self):
        before, after = api_proof()
        after["metadata"]["app/main.py"][0] = 0o777
        with self.assertRaisesRegex(contract.Refusal, "metadata_changed"):
            artifacts.prove_runtime("api", before, after)

    def test_web_node_and_libraries_remain_exact(self):
        proof = {"node": "v24.0.0", "next": "16.4.5", "react": "19.0.0", "reactDom": "19.0.0"}
        self.assertEqual(len(artifacts.prove_runtime("web", proof, proof)), 64)
        with self.assertRaisesRegex(contract.Refusal, "dependencies_changed"):
            artifacts.prove_runtime("web", proof, proof | {"node": "different"})
        with self.assertRaisesRegex(contract.Refusal, "dependencies_changed"):
            artifacts.prove_runtime("web", *api_proof())

    def test_candidates_extend_exact_base_without_image_config_changes(self):
        base = {"Os": "linux", "Architecture": "arm64", "RootFS": {"Layers": ["base"]},
                "Config": {"Entrypoint": ["python"], "Env": ["unchanged"]}}
        candidate = base | {"RootFS": {"Layers": ["base", "reviewed-overlay"]}}
        artifacts.prove_layers(base, candidate)
        for changed in (candidate | {"Architecture": "amd64"},
                        candidate | {"RootFS": {"Layers": ["different", "overlay"]}},
                        candidate | {"Config": {}}):
            with self.assertRaises(contract.Refusal):
                artifacts.prove_layers(base, changed)

    def test_manifest_rejects_partial_reused_and_mismatched_product(self):
        manifest = {"profile": contract.PROFILE, "product": contract.PRODUCT, "support": contract.PRODUCT, "images": {
            role: {"base": "sha256:" + str(n) * 64, "image": "sha256:" + str(n + 2) * 64,
                   "proof": str(n) * 64} for n, role in enumerate(contract.ROLES, 1)}}
        self.assertEqual(artifacts.validate_manifest(manifest), manifest)
        for changed in (manifest | {"product": contract.BASE}, manifest | {"images": {"api": manifest["images"]["api"]}},
                        manifest | {"images": {role: manifest["images"]["api"] for role in contract.ROLES}}):
            with self.assertRaises(contract.Refusal):
                artifacts.validate_manifest(changed)


if __name__ == "__main__":
    unittest.main()
