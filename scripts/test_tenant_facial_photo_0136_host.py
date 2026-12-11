"""Pinned loader closure and inventory remain separate from all mutable operations."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import global_postgresql_publication_caller as caller
from scripts import tenant_facial_photo_0136_bootstrap as bootstrap
from scripts import tenant_facial_photo_0136_host as host
from scripts.tenant_facial_photo_0136_contract import (
    PRODUCT,
    PROFILE,
    START,
    Refusal,
    digest,
)


class HostTests(unittest.TestCase):
    def test_pinned_import_closure_needs_no_untrusted_checkout_modules(self):
        root = Path(__file__).resolve().parents[1]
        allowed = tuple(dict.fromkeys((*caller.MODULES, *bootstrap.ALLOWED)))

        def read(*args):
            self.assertEqual(args[:2], ("cat-file", "blob"))
            return (root / args[2].split(":", 1)[1]).read_bytes()

        with patch.object(caller, "MODULES", allowed), caller.pinned_scripts(PRODUCT, read=read):
            from scripts.tenant_facial_photo_0136_host import main

            self.assertTrue(callable(main))

    def test_inventory_never_writes_state_builds_images_or_invokes_publication(self):
        runtime = Mock()
        runtime.collect.return_value = ({"synthetic": "plan"}, {}, {"jobs": {"processing": 1}})
        from scripts import login_photo_release_execute as previous
        from scripts import nginx_compose_provenance as files

        with patch.object(host, "read_manifest", return_value=None), \
                patch.object(host, "prepared_images", return_value={}) as artifacts, \
                patch.object(previous, "ensure_root") as directory, patch.object(files, "private_write") as write, \
                patch.object(host, "build_native") as build, patch.object(host, "publish") as publish:
            receipt = host.dispatch({"operation": "inventory", "support_sha": PRODUCT}, runtime)
        self.assertEqual(receipt["status"], "inventory_verified")
        for effect in (directory, write, build, publish):
            effect.assert_not_called()
        self.assertEqual(runtime.method_calls, [("collect", (None,), {})])
        artifacts.assert_called_once_with(runtime.run, PRODUCT)


class ManifestTests(unittest.TestCase):
    previous = "a" * 40
    current = "b" * 40

    def setUp(self):
        from scripts import login_photo_release_execute as previous
        from scripts import nginx_compose_provenance as files

        directory = tempfile.TemporaryDirectory(prefix="pyp-0136-")
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name).resolve()
        self.start_patch(patch.object(host, "STATE", self.state))
        self.start_patch(patch.object(previous, "ensure_root"))
        if os.name != "posix":
            # Windows lacks the POSIX ownership and open flags. Exercise selection against real
            # files and exclusive writes here, and the real filesystem adapter in Linux CI.
            self.start_patch(patch.object(files, "private_directory"))
            self.start_patch(patch.object(files, "private_read", Path.read_bytes))
            self.start_patch(patch.object(files, "private_write", self.write_exclusive))
        self.legacy = self.state / (PRODUCT + ".json")
        self.current_path = self.state / f"{PRODUCT}-{self.current}.json"
        self.original = self.manifest(self.previous)
        self.original_bytes = json.dumps(self.original, indent=2).encode()
        files.private_write(self.legacy, self.original_bytes)

    def start_patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def write_exclusive(path, data):
        with path.open("xb") as stream:
            stream.write(data)

    @staticmethod
    def manifest(support):
        return {"profile": PROFILE, "product": PRODUCT, "support": support,
                "images": {"api": {"base": "sha256:" + "1" * 64, "image": "sha256:" + "2" * 64, "proof": "3" * 64},
                           "web": {"base": "sha256:" + "4" * 64, "image": "sha256:" + "5" * 64, "proof": "6" * 64}}}

    def test_prepare_with_legacy_on_disk_creates_only_current_manifest(self):
        runtime = Mock()
        plan = {"schema": START}
        runtime.collect.return_value = (plan, {}, {"disk_free_bytes": 9 * 1024 ** 3})
        request = {"operation": "prepare", "support_sha": self.current, "approval": digest(plan)}
        manifest = self.manifest(self.current)
        with patch.object(host, "build_native", return_value=manifest) as build, redirect_stdout(io.StringIO()):
            receipt = host.dispatch(request, runtime)
            with self.assertRaisesRegex(Refusal, "manifest_already_prepared"):
                host.dispatch(request, runtime)
        build.assert_called_once()
        runtime.revalidate.assert_called_once_with(plan)
        self.assertEqual(receipt["manifest_fingerprint"], digest(manifest))
        self.assertEqual(json.loads(self.current_path.read_bytes()), manifest)
        self.assertEqual(host.read_manifest(self.current), manifest)
        self.assertEqual(host.read_manifest(self.previous), self.original)
        self.assertEqual(self.legacy.read_bytes(), self.original_bytes)

    def test_inventory_treats_other_support_legacy_as_absent_but_mutations_require_exact_manifest(self):
        runtime = Mock()
        runtime.collect.return_value = ({"schema": START}, {}, {})
        with patch.object(host, "prepared_images", return_value={}), \
                patch.object(host, "publish") as publish, patch.object(host, "recover") as recover:
            receipt = host.dispatch({"operation": "inventory", "support_sha": self.current}, runtime)
            self.assertFalse(receipt["activity"]["manifest_present"])
            runtime.collect.assert_called_once_with(None)
            for operation in ("publish", "recover", "recovery-inventory"):
                with self.subTest(operation=operation), self.assertRaisesRegex(Refusal, "manifest_missing"):
                    host.dispatch({"operation": operation, "support_sha": self.current}, runtime)
        publish.assert_not_called()
        recover.assert_not_called()
        self.assertFalse(self.current_path.exists())

    def test_current_manifest_with_wrong_support_blocks_even_when_legacy_matches(self):
        from scripts.nginx_compose_provenance import private_write

        requested = self.state / f"{PRODUCT}-{self.previous}.json"
        private_write(requested, json.dumps(self.manifest(self.current)).encode())
        with self.assertRaisesRegex(Refusal, "manifest_support_changed"):
            host.read_manifest(self.previous, optional=True)

    def test_malformed_manifest_does_not_fall_back(self):
        from scripts.nginx_compose_provenance import private_write

        private_write(self.current_path, b"{broken")
        with self.assertRaises(json.JSONDecodeError):
            host.read_manifest(self.current, optional=True)

    @unittest.skipUnless(os.name == "posix", "real no-follow open is POSIX")
    def test_dangling_manifest_symlink_is_not_considered_absent(self):
        self.current_path.symlink_to(self.state / "absent")
        with self.assertRaises(OSError) as raised:
            host.read_manifest(self.current, optional=True)
        self.assertNotIsInstance(raised.exception, FileNotFoundError)

    def test_invalid_legacy_blocks_preparation_instead_of_treating_it_as_missing(self):
        self.legacy.write_bytes(b"{}")
        runtime = Mock()
        with patch.object(host, "build_native") as build, self.assertRaisesRegex(Refusal, "manifest_invalid"):
            host.dispatch({"operation": "prepare", "support_sha": self.current}, runtime)
        build.assert_not_called()
        runtime.collect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
