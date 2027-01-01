import base64
import gzip
import hashlib
import json
import os
import unittest
from contextlib import contextmanager
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.embedded_gallery_image_review import (
    overlay_reader,
    parse_request,
    regular_file,
    remote_source,
    review,
    scan_image,
    validated_report,
)
from scripts.embedded_gallery_promotion_inputs import ROLES


def digest(content):
    return "sha256:" + hashlib.sha256(content).hexdigest()


def tar_split(entries):
    return gzip.compress("".join(json.dumps({**entry, "position": index}) + "\n"
                                 for index, entry in enumerate(entries)).encode())


def segment(data):
    return {"type": 2, "payload": base64.b64encode(data).decode()}


class OverlayFixture:
    def __init__(self):
        config = b'{"history":[{"created_by":"synthetic build"}]}'
        self.identity = digest(config)
        self.secret = b"-----BEGIN" + b" PRIVATE KEY-----"
        self.first = digest(b"header" + self.secret + b"padding")
        self.second = digest(b".wh.sensitive")
        self.second_chain = digest(f"{self.first} {self.second}".encode())
        self.original = "a" * 64
        self.whiteout = "b" * 64
        self.layer_path = f"image/overlay2/layerdb/sha256/{self.first[7:]}"
        self.metadata_path = self.layer_path + "/tar-split.json.gz"
        self.file_path = f"overlay2/{self.original}/diff/sensitive"
        second_path = f"image/overlay2/layerdb/sha256/{self.second_chain[7:]}"
        self.files = {
            f"image/overlay2/imagedb/content/sha256/{self.identity[7:]}": config,
            self.layer_path + "/cache-id": self.original.encode(),
            self.metadata_path: tar_split([
                segment(b"header"), {"type": 1, "size": len(self.secret), "name": "./sensitive"}, segment(b"padding"),
            ]),
            self.file_path: self.secret,
            second_path + "/cache-id": self.whiteout.encode(),
            second_path + "/tar-split.json.gz": tar_split([segment(b".wh.sensitive"), {"type": 1, "size": 0}]),
        }

    @contextmanager
    def read_file(self, path):
        with BytesIO(self.files[path]) as file:
            yield file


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
        self.assertEqual(expected, [self.layer])
        self.calls.append(identity)
        return ["private_key"]

    def test_original_layer_is_scanned_even_when_later_layer_removes_the_file(self):
        fixture = OverlayFixture()
        result = scan_image(fixture.identity, [fixture.first, fixture.second], fixture.read_file)
        self.assertEqual(result, ["private_key"])

    def test_modified_layer_file_cannot_count_as_covered(self):
        fixture = OverlayFixture()
        fixture.files[fixture.file_path] = b"x" * len(fixture.secret)
        with self.assertRaisesRegex(ValueError, "^reference_layer_coverage$"):
            scan_image(fixture.identity, [fixture.first], fixture.read_file)

    def test_layer_metadata_cannot_escape_the_layer_directory(self):
        fixture = OverlayFixture()
        fixture.files[fixture.metadata_path] = tar_split([{"type": 1, "size": 1, "name": "../../unrelated"}])
        with self.assertRaisesRegex(ValueError, "^reference_storage_path$"):
            scan_image(fixture.identity, [fixture.first], fixture.read_file)

    def test_unsupported_store_is_refused_before_opening_files(self):
        def inspect(*args):
            self.assertEqual(args[:2], ("info", "--format"))
            return json.dumps({"driver": "overlayfs", "status": [], "root": "/var/lib/docker"})

        with self.assertRaisesRegex(ValueError, "^reference_storage_unsupported$"):
            overlay_reader(inspect)

    @unittest.skipUnless(os.open in os.supports_dir_fd, "requer abertura relativa POSIX")
    def test_layer_storage_rejects_symbolic_links(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "regular").write_bytes(b"fixture")
            (root / "symlink").symlink_to(root / "regular")
            with regular_file(root, "regular") as file:
                self.assertEqual(file.read(), b"fixture")
            with self.assertRaisesRegex(ValueError, "^reference_storage_file$"), regular_file(root, "symlink"):
                self.fail("abriu link simbólico")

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
