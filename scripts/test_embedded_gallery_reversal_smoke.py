import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.embedded_gallery_promotion_inputs import ROLES
from scripts.embedded_gallery_reversal_smoke import (
    FROM,
    TO,
    main,
    receive_reference,
    smoke,
)

ENV = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
IMAGES = {role: f"sha256:{digit * 64}" for role, digit in zip(ROLES, "1234", strict=True)}
MIGRATE = "sha256:" + "5" * 64


class ReversalSmokeTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.wrong_image = False
        self.fail_migration = False

    def command(self, *args):
        self.calls.append(args)
        if args[:2] == ("image", "inspect"):
            return json.dumps([{"Id": args[2], "Os": "linux",
                                "Architecture": "amd64" if self.wrong_image else "arm64"}]).encode()
        if self.fail_migration and args[-2:] == ("upgrade", TO):
            raise subprocess.CalledProcessError(1, args)
        return b""

    def run_smoke(self):
        return smoke(IMAGES, MIGRATE, run=self.command, environment=ENV, architecture="aarch64")

    def test_sequence_isolated_and_cleans_only_its_resources(self):
        result = self.run_smoke()
        self.assertEqual(result["state"], "orm_compatibility_smoke_passed")
        [network] = [args[-1] for args in self.calls if args[:3] == ("network", "create", "--internal")]
        containers = [args for args in self.calls if args[0] == "run"]
        self.assertTrue(all("--network" in args and network in args and "--pull=never" in args for args in containers))
        self.assertTrue(all("-p" not in args and "--privileged" not in args for args in containers))
        self.assertEqual(containers[2][-3:], (MIGRATE, "upgrade", TO))
        self.assertEqual(containers[3][-3], IMAGES["api"])
        self.assertEqual(containers[4][-3], IMAGES["worker"])
        self.assertEqual(self.calls[-2:], [("rm", "-f", network + "-db"), ("network", "rm", network)])

    def test_wrong_runner_never_calls_docker(self):
        with self.assertRaisesRegex(ValueError, "^disposable_arm64_runner_required$"):
            smoke(IMAGES, MIGRATE, run=self.command, environment={}, architecture="aarch64")
        self.assertEqual(self.calls, [])

    def test_wrong_image_platform_stops_before_network_creation(self):
        self.wrong_image = True
        with self.assertRaisesRegex(ValueError, "^image_identity$"):
            self.run_smoke()
        self.assertEqual(len(self.calls), 1)

    def test_migration_failure_does_not_run_compatibility_checks(self):
        self.fail_migration = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_smoke()
        self.assertEqual([args[0] for args in self.calls[-3:]], ["run", "rm", "network"])



class ReferenceReceptionTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.identity = IMAGES["api"]
        self.local_images = b""
        self.loaded_identity = self.identity
        self.archive = None

    def docker_command(self, *args):
        self.calls.append(args[:2])
        if args[1] == "ls":
            return self.local_images
        if args[1] == "load":
            self.archive = Path(args[-1])
            self.assertEqual(self.archive.read_bytes(), b"image fixture")
        if args[1] == "inspect":
            return json.dumps([{"Id": self.loaded_identity, "Os": "linux", "Architecture": "arm64"}]).encode()
        return b""

    def receive(self, transfer, *, environment=ENV):
        receive_reference([sys.executable, "-c", transfer], self.identity, timeout=10,
                          run=self.docker_command, environment=environment, architecture="aarch64")

    def test_success_loads_then_confirms_image_and_removes_temporary_archive(self):
        self.receive("print('image fixture', end='')")
        self.assertEqual(self.calls, [("image", "ls"), ("image", "load"), ("image", "inspect")])
        self.assertFalse(self.archive.exists())

    def test_failed_export_never_loads_even_after_receiving_bytes(self):
        with self.assertRaisesRegex(RuntimeError, "^reference_transfer_failed$"):
            self.receive("print('image fixture', end=''); raise SystemExit(1)")
        self.assertEqual(self.calls, [("image", "ls")])

    def test_preexisting_image_cannot_mask_incorrect_transfer(self):
        self.local_images = f"{self.identity}\n".encode()
        with self.assertRaisesRegex(ValueError, "^reference_image_already_present$"):
            self.receive("raise AssertionError('must not run')")
        self.assertEqual(self.calls, [("image", "ls")])

    def test_different_loaded_image_is_rejected_and_archive_removed(self):
        self.loaded_identity = IMAGES["web"]
        with self.assertRaisesRegex(ValueError, "^image_identity$"):
            self.receive("print('image fixture', end='')")
        self.assertFalse(self.archive.exists())

    def test_cli_passes_only_the_expected_image_for_the_selected_role(self):
        with TemporaryDirectory() as directory:
            inputs = Path(directory) / "inputs.json"
            inputs.write_text(json.dumps({
                "schema_from": FROM, "schema_to": TO, "previous_images": IMAGES, "inventory_fingerprint": "fixture",
            }), encoding="utf-8")
            ssh = ["ssh", "runner@example.invalid", "fixture-command"]
            argv = ["smoke", "--inputs", str(inputs), "--receive-role", "worker", "--", *ssh]
            with (patch.object(sys, "argv", argv), patch("sys.stdout", new_callable=io.StringIO) as output,
                  patch("scripts.embedded_gallery_reversal_smoke.receive_reference") as receive):
                main()
            receive.assert_called_once_with(ssh, IMAGES["worker"], timeout=420)
            self.assertEqual(json.loads(output.getvalue()), {
                "state": "reference_received", "role": "worker", "image": IMAGES["worker"],
                "inventory_fingerprint": "fixture",
            })
