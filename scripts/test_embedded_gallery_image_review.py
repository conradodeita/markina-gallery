import gzip
import hashlib
import json
import tarfile
import unittest
from copy import deepcopy
from io import BytesIO

from scripts.embedded_gallery_image_review import (
    parse_request,
    remote_source,
    review,
    scan_archive,
    validated_report,
)
from scripts.embedded_gallery_promotion_inputs import ROLES


def digest(content):
    return "sha256:" + hashlib.sha256(content).hexdigest()


def tar_bytes(entries):
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        for name, data in entries.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, BytesIO(data))
    return output.getvalue()


class ImageReviewTest(unittest.TestCase):
    def setUp(self):
        inventory = {
            "schema": "20261213_0138",
            "services": {service: {"image": digest(role.encode())} for role, service in ROLES.items()},
        }
        self.inventory = {"inventory": inventory, "fingerprint": digest(json.dumps(inventory, sort_keys=True).encode())[7:]}
        self.request = parse_request(self.inventory, ROLES)
        self.layer = digest(b"layer")
        self.calls = []

    def inspect(self, *args):
        self.assertEqual(args[:2], ("image", "inspect"))
        return json.dumps([{
            "Id": args[2],
            "Os": "linux",
            "Architecture": "arm64",
            "RootFS": {"Layers": [self.layer]},
            "Config": {"Labels": {"org.opencontainers.image.revision": "e" * 40}, "Env": ["SYNTHETIC=private"]},
            "RepoDigests": [f"private.example/registry@{digest(b'manifest')}"],
        }])

    def fake_scan(self, identity, expected):
        self.assertEqual(expected, {identity, self.layer})
        self.calls.append(identity)
        return ["private_key"]

    def test_original_layer_is_scanned_even_when_later_layer_removes_the_file(self):
        config = b'{"history":[{"created_by":"synthetic build"}]}'
        original = tar_bytes({"sensitive": b"-----BEGIN" + b" PRIVATE KEY-----"})
        whiteout = tar_bytes({".wh.sensitive": b""})
        image = tar_bytes({"config.json": config, "blobs/original": gzip.compress(original), "blobs/whiteout": whiteout})
        expected = {digest(config), digest(original), digest(whiteout)}
        self.assertEqual(scan_archive(BytesIO(image), expected), ["private_key"])

    def test_missing_or_different_member_cannot_count_as_covered(self):
        image = tar_bytes({"config.json": b"config", "layer.tar": b"incorrect layer"})
        with self.assertRaisesRegex(ValueError, "^reference_layer_coverage$"):
            scan_archive(BytesIO(image), {digest(b"config"), digest(b"expected layer")})

    def test_reviews_all_four_images_and_returns_no_raw_config_or_registry(self):
        report = review(self.request, ROLES, lambda: self.inventory, self.inspect, self.fake_scan)
        self.assertEqual(self.calls, list(self.request["images"].values()))
        self.assertTrue(all(image["layers_checked"] == 1 for image in report["images"].values()))
        self.assertNotIn("SYNTHETIC", json.dumps(report))
        self.assertNotIn("private.example", json.dumps(report))
        self.assertEqual(validated_report(self.request, report), report)

    def test_no_result_when_inventory_changes_after_the_last_image(self):
        changed = deepcopy(self.inventory)
        changed["fingerprint"] = "0" * 64
        observations = iter((self.inventory, changed))
        with self.assertRaisesRegex(ValueError, "^reference_inventory_changed$"):
            review(self.request, ROLES, lambda: next(observations), self.inspect, self.fake_scan)

    def test_report_rejects_payload_in_place_of_an_allowlisted_field(self):
        report = review(self.request, ROLES, lambda: self.inventory, self.inspect, self.fake_scan)
        report["images"]["api"]["indicators"] = {"private_key": "unreviewed text"}
        with self.assertRaisesRegex(ValueError, "^reference_report_indicators$"):
            validated_report(self.request, report)

    def test_remote_payload_compiles_without_local_module_imports_on_the_host(self):
        compile(remote_source(self.request, ROLES), "fixture", "exec")
