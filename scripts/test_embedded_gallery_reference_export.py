import gzip
import json
import unittest
from datetime import datetime, timezone
from io import BytesIO

from scripts.embedded_gallery_promotion_inputs import ROLES
from scripts.embedded_gallery_reference_export import export_reference, serve_reference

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



class RestrictedReferenceCommandTest(unittest.TestCase):
    def setUp(self):
        self.run_id = "12345"
        self.sha = "b" * 40
        self.now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.policy = {
            "run": self.run_id,
            "sha": self.sha,
            "inventory_fingerprint": FINGERPRINT,
            "expires_at": "2027-01-01T01:00:00Z",
            "images": {role: f"sha256:{digit * 64}" for role, digit in zip(ROLES, "2314", strict=True)},
        }
        self.output = BytesIO()

    def command(self, *, run=None, sha=None, fingerprint=FINGERPRINT, role="worker", identity=IMAGE):
        return f"MARKINA_EMBEDDED_REFERENCE_EXPORT {run or self.run_id} {sha or self.sha} {fingerprint} {role} {identity}"

    def serve(self, command):
        def export(role, identity, fingerprint, output):
            self.assertEqual((role, identity, fingerprint), ("worker", IMAGE, FINGERPRINT))
            output.write(b"image bytes")

        serve_reference(command, self.output, now=self.now, load_policy=lambda: self.policy, export=export)

    def test_valid_command_writes_only_selected_image(self):
        self.serve(self.command())
        self.assertEqual(self.output.getvalue(), b"image bytes")

    def test_free_form_command_and_additional_parameters_rejected_before_reading_policy(self):
        def unavailable():
            self.fail("the policy must not be opened for an unsupported command")

        for command in ("", "bash -i", self.command() + " extra", self.command(role="edge")):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, "^reference_command$"):
                serve_reference(command, self.output, now=self.now, load_policy=unavailable)
        self.assertEqual(self.output.getvalue(), b"")

    def test_expiration_rejects_export_at_the_exact_deadline(self):
        self.policy["expires_at"] = "2027-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "^reference_approval_expired$"):
            self.serve(self.command())
        self.assertEqual(self.output.getvalue(), b"")

    def test_command_cannot_substitute_run_release_fingerprint_or_image(self):
        mismatches = {
            "run": "54321", "sha": "d" * 40, "fingerprint": "e" * 64, "identity": "sha256:" + "f" * 64,
        }
        for field, value in mismatches.items():
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "^reference_approval_"):
                self.serve(self.command(**{field: value}))
        self.assertEqual(self.output.getvalue(), b"")

    def test_missing_approval_does_not_start_export(self):
        def unavailable():
            raise FileNotFoundError

        with self.assertRaises(FileNotFoundError):
            serve_reference(self.command(), self.output, now=self.now, load_policy=unavailable)
        self.assertEqual(self.output.getvalue(), b"")
