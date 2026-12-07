"""Synthetic source/artifact contracts; no host, network or product data."""

import gzip
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.web_only_release_contract import (
    PROFILE,
    digest,
    tag,
    validate_archive,
    validate_manifest,
    validate_paths,
)


class ContractTests(unittest.TestCase):
    def artifact(self, directory, *, architecture="arm64", tags=None, traversal=False, role="web"):
        product = "a" * 40
        config = json.dumps({"os": "linux", "architecture": architecture, "config": {"Labels": {
            "org.opencontainers.image.revision": product, "com.markina-gallery.build-target": role,
        }}}).encode()
        config_id = hashlib.sha256(config).hexdigest()
        entries = [{"Config": config_id + ".json", "RepoTags": tags or [tag(product)], "Layers": ["layer.tar"]}]
        path = directory / "web-images.tar.gz"
        with gzip.open(path, "wb") as compressed, tarfile.open(fileobj=compressed, mode="w") as archive:
            for name, content in {config_id + ".json": config, "manifest.json": json.dumps(entries).encode(),
                                  "layer.tar": b"", **({"../escape": b"x"} if traversal else {})}.items():
                info = tarfile.TarInfo(name)
                info.size = len(content)
                archive.addfile(info, io.BytesIO(content))
        manifest = {"profile": PROFILE, "product_sha": product, "support_sha": "b" * 40,
                    "build_run_id": 42, "image_id": "sha256:" + config_id, "tag": tag(product),
                    "archive_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "archive_size": path.stat().st_size}
        return path, manifest

    def test_accepts_focused_frontend_fix(self):
        validate_paths(["frontend/app/admin/credits/page.tsx", "openspec/changes/fix/tasks.md"])

    def test_rejects_backend_runtime_dependencies_and_traversal(self):
        for path in ["backend/app/main.py", "docker/docker-compose.yml", "frontend/package-lock.json",
                     "frontend/Dockerfile", "frontend/next.config.ts", "frontend/../secret", ".env"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_paths(["frontend/app/page.tsx", path])
        with self.assertRaises(ValueError):
            validate_paths([])

    def test_accepts_verified_single_arm64_image(self):
        with tempfile.TemporaryDirectory() as directory:
            path, manifest = self.artifact(Path(directory))
            validate_archive(path, manifest)

    def test_rejects_bad_architecture_extra_tag_and_unsafe_tar(self):
        for options in [{"architecture": "amd64"}, {"tags": [tag("a" * 40), "latest"]}, {"traversal": True}]:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as directory:
                path, manifest = self.artifact(Path(directory), **options)
                with self.assertRaises(ValueError):
                    validate_archive(path, manifest)

    def test_rejects_corruption_and_manifest_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            path, manifest = self.artifact(Path(directory))
            for field, bad in [("profile", "wallet"), ("archive_size", 0), ("build_run_id", True),
                               ("tag", "web:latest"), ("image_id", "sha256:wrong")]:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    validate_manifest(manifest | {field: bad})
            path.write_bytes(path.read_bytes() + b"corrupt")
            with self.assertRaises(ValueError):
                validate_archive(path, manifest)

    def test_fingerprint_is_stable_and_sensitive_to_artifact(self):
        self.assertEqual(digest({"a": 1, "b": 2}), digest({"b": 2, "a": 1}))
        self.assertNotEqual(digest({"image": "old"}), digest({"image": "new"}))


if __name__ == "__main__":
    unittest.main()
