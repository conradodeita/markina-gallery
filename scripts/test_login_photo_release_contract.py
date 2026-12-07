"""Verify the 0135 bundle contracts without Docker or production."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts import test_web_only_release_contract as fixtures
from scripts.login_photo_release_contract import PROFILE, ROLES, verify_artifacts

REVISION = "a" * 40


class BundleTests(TestCase):
    def bundle(self, directory, api_role="api"):
        manifest = {"profile": PROFILE, "revision": REVISION, "build_run_id": 42, "images": {}}
        for role in ROLES:
            tag = f"pyp-login-photo-stage-{role}:{REVISION}"
            path, image = fixtures.ContractTests().artifact(
                directory, tags=[tag], role=api_role if role == "api" else "web",
            )
            path.rename(directory / f"{role}.tar.gz")
            manifest["images"][role] = {key: image[key] for key in ("image_id", "archive_sha256", "archive_size")}
            manifest["images"][role]["tag"] = tag
        return manifest

    def test_validates_pair_and_binds_build(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = self.bundle(directory)
            self.assertEqual(verify_artifacts(directory, manifest, REVISION, 42), manifest)
            for revision, run in (("b" * 40, 42), (REVISION, 43)):
                with self.assertRaisesRegex(ValueError, "manifest_invalid"):
                    verify_artifacts(directory, manifest, revision, run)

    def test_refuses_tag_and_corrupt_archive(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = self.bundle(directory)
            changed = deepcopy(manifest)
            changed["images"]["api"]["tag"] = "markina-gallery-api:latest"
            with self.assertRaisesRegex(ValueError, "image_manifest_invalid"):
                verify_artifacts(directory, changed, REVISION, 42)
            api = directory / "api.tar.gz"
            api.write_bytes(api.read_bytes() + b"tampered")
            with self.assertRaisesRegex(ValueError, "archive_size_invalid"):
                verify_artifacts(directory, manifest, REVISION, 42)

    def test_refuses_wrong_role_even_with_matching_archive_hash(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = self.bundle(directory, api_role="worker")
            with self.assertRaisesRegex(ValueError, "image_invalid"):
                verify_artifacts(directory, manifest, REVISION, 42)
