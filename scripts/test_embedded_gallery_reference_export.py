import gzip
import json
import unittest
from io import BytesIO

from scripts.embedded_gallery_promotion_inputs import ROLES
from scripts.embedded_gallery_reference_export import export_reference

FINGERPRINT = "a" * 64
IMAGE = "sha256:" + "1" * 64


class ReferenceExportTest(unittest.TestCase):
    def setUp(self):
        self.output = BytesIO()
        self.calls = []
        self.fingerprints = [FINGERPRINT, FINGERPRINT]
        self.image = IMAGE
        self.architecture = "arm64"

    def collect(self):
        return {
            "fingerprint": self.fingerprints.pop(0),
            "inventory": {"schema": "20261213_0138", "services": {ROLES["worker"]: {"image": self.image}}},
        }

    def inspect(self, *args):
        self.assertEqual(args, ("image", "inspect", IMAGE))
        return json.dumps([{"Id": IMAGE, "Os": "linux", "Architecture": self.architecture}]).encode()

    def stream(self, image, output):
        self.calls.append(image)
        output.write(gzip.compress(b"synthetic docker image tar"))

    def export(self, role="worker"):
        export_reference(role, IMAGE, FINGERPRINT, self.output,
                         collect=self.collect, inspect=self.inspect, stream=self.stream)

    def test_streams_only_approved_image(self):
        self.export()
        self.assertEqual(self.calls, [IMAGE])
        self.assertEqual(gzip.decompress(self.output.getvalue()), b"synthetic docker image tar")
        self.assertEqual(self.fingerprints, [])

    def test_rejects_image_or_platform_drift_before_streaming(self):
        self.image = "sha256:" + "2" * 64
        with self.assertRaisesRegex(ValueError, "^reference_image_changed$"):
            self.export()
        self.image = IMAGE
        self.architecture = "amd64"
        with self.assertRaisesRegex(ValueError, "^reference_image_identity$"):
            self.export()
        self.assertEqual(self.output.getvalue(), b"")

    def test_rejects_unrelated_role(self):
        with self.assertRaisesRegex(ValueError, "^reference_role$"):
            self.export("edge")
        self.assertEqual(self.calls, [])

    def test_refuses_post_export_drift_so_caller_discards_archive(self):
        self.fingerprints[1] = "b" * 64
        with self.assertRaisesRegex(ValueError, "^reference_inventory_changed$"):
            self.export()
        self.assertEqual(self.calls, [IMAGE])

    def test_propagates_stream_failure(self):
        def broken_stream(_image, _output):
            raise OSError("synthetic")

        with self.assertRaises(OSError):
            export_reference("worker", IMAGE, FINGERPRINT, self.output,
                             collect=self.collect, inspect=self.inspect, stream=broken_stream)
        self.assertEqual(self.fingerprints, [FINGERPRINT])
