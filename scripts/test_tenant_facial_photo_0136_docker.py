"""Opt-in local Docker rehearsal: owned disposable containers, no ports or volumes."""

import json
import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

from scripts import tenant_facial_photo_0136_runtime as runtime
from scripts.tenant_facial_photo_0136_contract import MARKER, PRODUCT, Refusal
from scripts.test_tenant_facial_photo_0136_oneoff import Journal


def api(method, path, body=None):
    from scripts.nginx_compose_provenance import UnixDocker

    connection = UnixDocker("localhost", timeout=10)
    try:
        connection.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        result = response.read()
        if response.status not in {200, 201, 204, 304}:
            raise AssertionError("synthetic Docker API refused " + str(response.status))
        return json.loads(result) if result else None
    finally:
        connection.close()


class LocalRuntime(runtime.Runtime):
    def __init__(self, identities):
        self.identities, self.calls = identities, []
        self.recovery_transient = []

    def check(self):
        pass  # This adapter has no production authorizer; it can only address owned fixtures below.

    def items(self):
        return {identity: api("GET", "/containers/" + identity + "/json") for identity in self.identities}

    def create(self, name, body):
        item = api("POST", "/containers/create?name=" + quote(name, safe=""), body)
        self.identities.add(item["Id"])
        return item["Id"]

    def run(self, *args, **kwargs):
        self.calls.append(args)
        verb = args[0]
        if verb == "network":
            return json.dumps([api("GET", "/networks/" + args[2])]).encode()
        identity = args[-1] if verb != "rename" else args[1]
        if identity not in self.identities:
            raise AssertionError("Docker rehearsal may only address its exact fixture IDs")
        path = "/containers/" + identity
        if verb == "inspect":
            return json.dumps([api("GET", path + "/json")]).encode()
        if verb == "update":
            api("POST", path + "/update", {"RestartPolicy": {"Name": args[1].split("=", 1)[1],
                                                              "MaximumRetryCount": 0}})
        elif verb == "kill":
            api("POST", path + "/kill?signal=" + args[1].split("=", 1)[1])
        elif verb == "start":
            api("POST", path + "/start")
        elif verb == "rename":
            api("POST", path + "/rename?name=" + quote(args[2], safe=""))
        else:
            raise AssertionError("Docker rehearsal verb outside allowlist")
        return b""


@unittest.skipUnless(os.getenv("PYP_0136_DOCKER_REHEARSAL") == "1", "explicit isolated Docker rehearsal required")
class DockerTests(unittest.TestCase):
    def setUp(self):
        self.task = "pyp-facial-0136-rehearsal-" + uuid4().hex
        self.labels = {"io.pickyourpic.task": self.task}
        self.identities = set()
        self.network = api("POST", "/networks/create", {"Name": self.task, "Driver": "bridge", "Labels": self.labels})["Id"]
        self.local = LocalRuntime(self.identities)

    def tearDown(self):
        for identity in self.identities:
            item = api("GET", "/containers/" + identity + "/json")
            self.assertEqual(item["Config"]["Labels"]["io.pickyourpic.task"], self.task)
            if item["State"]["Running"]:
                api("POST", "/containers/" + identity + "/kill?signal=SIGINT")
                deadline = time.monotonic() + 15
                while api("GET", "/containers/" + identity + "/json")["State"]["Running"]:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.1)
            api("DELETE", "/containers/" + identity)
        network = api("GET", "/networks/" + self.network)
        self.assertEqual(network["Labels"], self.labels)
        api("DELETE", "/networks/" + self.network)

    def fixture(self, *, ignore_term=False):
        # Keep the program explicit rather than relying on shell PID/signal forwarding.
        code = "import signal,time\nstopped=[]\nsignal.signal(signal.SIGTERM,lambda *a: " + (
            "None" if ignore_term else "stopped.append(True)") + ")\nwhile not stopped: time.sleep(.05)\ntime.sleep(.3)\n"
        labels = self.labels | {"com.docker.compose.service": "api", "com.docker.compose.project": self.task}
        name = self.task + "-api"
        image = os.environ["PYP_0136_REHEARSAL_IMAGE"]
        body = {"Image": image, "Entrypoint": ["python"], "Cmd": ["-B", "-c", code], "Labels": labels,
                "Healthcheck": {"Test": ["CMD", "python", "-c", "pass"], "Interval": 1000000000,
                                "Timeout": 5000000000, "Retries": 3},
                "HostConfig": {"ReadonlyRootfs": True, "RestartPolicy": {"Name": "unless-stopped", "MaximumRetryCount": 0},
                               "Memory": 134217728, "NanoCpus": 500000000, "CapDrop": ["ALL"],
                               "SecurityOpt": ["no-new-privileges"], "NetworkMode": self.task},
                "NetworkingConfig": {"EndpointsConfig": {self.task: {"NetworkID": self.network, "Aliases": ["api"]}}}}
        identity = self.local.create(name, body)
        self.local.run("start", identity)
        self.local.healthy(identity)
        return identity, self.local.inspect(identity)

    def test_real_clone_prepared_before_original_stop_and_preserves_configuration(self):
        identity, original = self.fixture()
        journal = Journal()
        journal.fingerprint = uuid4().hex * 2
        self.local.manifest = {"profile": "tenant-facial-photo-0136-v1", "product": PRODUCT, "support": PRODUCT,
                               "images": {"api": {"base": "sha256:" + "a" * 64, "image": original["Image"],
                                                 "proof": "b" * 64},
                                          "web": {"base": "sha256:" + "c" * 64, "image": "sha256:" + "d" * 64,
                                                  "proof": "e" * 64}}}
        plan = {"roles": {"api": {"id": identity, "image": original["Image"],
                                   "configuration": runtime.configuration(original),
                                   "restart": original["HostConfig"]["RestartPolicy"]}},
                "networks": {"api": runtime.networks(original)}}
        candidate = self.local.prepare_candidate("api", plan, original, self.local.manifest, journal)
        self.assertTrue(self.local.inspect(identity)["State"]["Running"])
        self.assertEqual(self.local.inspect(candidate)["State"]["Status"], "created")
        self.assertEqual(self.local.inspect(candidate)["Config"]["Labels"][MARKER], journal.fingerprint)
        with patch.dict(runtime.NAMES, {"api": original["Name"].lstrip("/")}):
            started = time.monotonic()
            self.local.stop("api", identity, plan, journal)
            self.assertGreaterEqual(time.monotonic() - started, .3)
        self.assertEqual(self.local.inspect(identity)["State"]["ExitCode"], 0)
        self.assertEqual(runtime.configuration(self.local.inspect(identity)), runtime.configuration(original))
        # Exercise real rename/start/health and reversal, while retaining both IDs.
        self.local.run("start", identity)
        self.local.healthy(identity)
        with patch.dict(runtime.NAMES, {"api": original["Name"].lstrip("/")}):
            began = time.monotonic()
            self.local.activate("api", plan, candidate, journal)
            self.assertFalse(self.local.inspect(identity)["State"]["Running"])
            self.assertTrue(self.local.inspect(candidate)["State"]["Running"])
            print(f"synthetic API activation and health: {time.monotonic() - began:.3f}s")
            self.local.restore("api", plan, candidate, journal)
        self.assertEqual(self.local.inspect(identity)["Name"], original["Name"])
        self.assertTrue(self.local.inspect(identity)["State"]["Running"])
        self.assertFalse(self.local.inspect(candidate)["State"]["Running"])
        self.assertFalse(any(call[0] == "stop" or "--signal=SIGKILL" in call for call in self.local.calls))

    def test_timeout_leaves_owned_process_running_and_never_force_kills(self):
        identity, original = self.fixture(ignore_term=True)
        journal = Journal()
        plan = {"roles": {"api": {"id": identity, "image": original["Image"],
                                   "configuration": runtime.configuration(original)}}}
        with patch.dict(runtime.NAMES, {"api": original["Name"].lstrip("/")}), \
                patch.object(runtime.time, "monotonic", side_effect=[0, 121]), \
                self.assertRaisesRegex(Refusal, "graceful_stop_timeout"):
            self.local.stop("api", identity, plan, journal)
        self.assertTrue(self.local.inspect(identity)["State"]["Running"])
        self.assertEqual(self.local.inspect(identity)["HostConfig"]["RestartPolicy"], original["HostConfig"]["RestartPolicy"])
        self.assertFalse(any("--signal=SIGKILL" in call or call[0] == "stop" for call in self.local.calls))


if __name__ == "__main__":
    unittest.main()
