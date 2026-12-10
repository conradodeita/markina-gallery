"""Pinned loader closure and inventory remain separate from all mutable operations."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import global_postgresql_publication_caller as caller
from scripts import tenant_facial_photo_0136_bootstrap as bootstrap
from scripts import tenant_facial_photo_0136_host as host
from scripts.tenant_facial_photo_0136_contract import PRODUCT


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


if __name__ == "__main__":
    unittest.main()
