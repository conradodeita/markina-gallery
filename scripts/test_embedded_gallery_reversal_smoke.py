import json
import subprocess
import unittest

from scripts.embedded_gallery_promotion_inputs import ROLES
from scripts.embedded_gallery_reversal_smoke import TO, smoke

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
