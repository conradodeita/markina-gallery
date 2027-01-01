import json
import unittest
from pathlib import Path

import yaml

from scripts import embedded_gallery_release_inventory as probe


class InventoryTest(unittest.TestCase):
    def setUp(self):
        self.containers = [
            {
                "Name": "/" + name, "Id": str(index) * 64, "Image": "sha256:" + "0" * 64,
                "State": {"Running": True, "StartedAt": "synthetic", "Health": {"Status": "healthy"}},
                "NetworkSettings": {"Networks": {network: {"Aliases": [name, "other"]} for network in networks}},
                "Config": {"Env": ["TEST_SECRET=must-not-be-exported"]}, "HostConfig": {},
                "Mounts": [
                    {"Type": "bind", "Source": "/synthetic/private", "Destination": destination, "RW": name == probe.NPM}
                    for destination in probe.PROXY_MOUNTS.get(name, ())
                ],
            }
            for index, (name, networks) in enumerate(probe.SERVICES.items())
        ]
        self.config = {
            "public_route": f'server_name {probe.ORIGIN};\nset $server "{probe.PROXY}";\nset $port 80;\n',
            "wildcard_route": f"proxy_pass http://{probe.PROXY}:80;",
            "signup_route": f"set $pyp_signup_upstream {probe.PROXY}:80;",
            "internal_route": f"proxy_pass http://{probe.API}:8000;\nproxy_pass http://{probe.WEB}:3000;",
            "internal_main": "events {}",
        }
        self.versions = iter(["20261213_0138"] * 2)

    def run_probe(self, *args, data=None):
        if args[:2] == ("container", "inspect"):
            self.assertEqual(args[2:], tuple(probe.SERVICES))
            return json.dumps(self.containers).encode()
        if args[:2] == ("exec", "-i"):
            self.assertIn(b"SET TRANSACTION READ ONLY", data)
            return next(self.versions).encode()
        for role, (name, path) in probe.CONFIGS.items():
            index = list(probe.SERVICES).index(name)
            if args == ("exec", str(index) * 64, "cat", path):
                return self.config[role].encode()
        self.fail("Comando fora do inventário")

    def test_output_is_sanitized_and_fingerprinted(self):
        result = probe.collect(self.run_probe)
        self.assertEqual(result["inventory"]["schema"], "20261213_0138")
        self.assertEqual(result["inventory"]["routing"]["internal_proxy"], probe.PROXY)
        self.assertRegex(result["fingerprint"], r"^[a-f0-9]{64}$")
        for forbidden in ("TEST_SECRET", "/synthetic/private", "events {}", "proxy_pass"):
            self.assertNotIn(forbidden, json.dumps(result))

    def test_refuses_route_drift(self):
        self.config["internal_route"] = self.config["internal_route"].replace(probe.API, "other")
        with self.assertRaisesRegex(probe.InventoryRefused, "^api_route$"):
            probe.collect(self.run_probe)

    def test_accepts_nginx_variable_with_reviewed_web_alias(self):
        self.config["internal_route"] = (
            f"proxy_pass http://{probe.API}:8000;\n"
            f"set $markina_web http://{probe.WEB}:3000;\nproxy_pass $markina_web;\n"
        )
        self.assertEqual(probe.collect(self.run_probe)["inventory"]["routing"]["web"]["alias"], probe.WEB)
        self.config["internal_route"] += "set $markina_web http://outro:3000;\n"
        self.versions = iter(["20261213_0138"])
        with self.assertRaisesRegex(probe.InventoryRefused, "^web_route$"):
            probe.collect(self.run_probe)

    def test_refuses_revision_change_between_reads(self):
        self.versions = iter(["20261213_0138", "20261230_0139"])
        with self.assertRaisesRegex(probe.InventoryRefused, "^snapshot_drift$"):
            probe.collect(self.run_probe)

    def test_refuses_unexpected_proxy_mount(self):
        proxy = next(item for item in self.containers if item["Name"] == "/" + probe.PROXY)
        proxy["Mounts"][0]["RW"] = True
        with self.assertRaisesRegex(probe.InventoryRefused, "^proxy_mount_mode$"):
            probe.collect(self.run_probe)

    def test_workflow_is_manual_protected_and_preserves_the_report(self):
        root = Path(__file__).resolve().parents[1]
        workflow = yaml.safe_load(
            (root / ".github/workflows/embedded-gallery-release-inventory.yml").read_text(encoding="utf-8")
        )
        self.assertEqual(set(workflow[True]), {"workflow_dispatch"})
        job = workflow["jobs"]["inventory"]
        self.assertEqual(job["environment"], "production")
        self.assertIn("refs/heads/main", job["if"])
        self.assertEqual(job["permissions"], {"actions": "read", "contents": "read"})
        upload = next(step["with"] for step in job["steps"] if step.get("uses") == "actions/upload-artifact@v4")
        self.assertEqual(upload["name"], "embedded-gallery-inventory")
        self.assertEqual(upload["if-no-files-found"], "error")
        self.assertTrue(upload["path"].endswith("/embedded-gallery-inventory.json"))
