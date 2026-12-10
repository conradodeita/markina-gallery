"""No migration after an unverifiable backup; lost replies retain identity/evidence."""

import copy
import json
import unittest
from unittest.mock import patch

from scripts import tenant_facial_photo_0136_oneoff as operation
from scripts.tenant_facial_photo_0136_contract import FINAL, START, Refusal


class Journal:
    fingerprint = "a" * 64

    def __init__(self):
        self.rows = []

    def record(self, event, detail=None):
        self.rows.append({"event": event, "detail": detail})


class Runtime:
    def __init__(self, output):
        self.output, self.calls, self.container = output, [], None
        self.lost = False

    def check(self):
        pass

    def items(self):
        return {} if self.container is None else {"b" * 64: self.container}

    def inspect(self, _identity):
        return self.container

    def create(self, name, body):
        self.calls.append("create")
        self.container = {"Name": "/" + name, "Image": body["Image"], "Config": copy.deepcopy(body),
                          "HostConfig": body["HostConfig"], "RestartCount": 0,
                          "Mounts": [], "State": {"Status": "created", "Running": False}}
        if body["HostConfig"].get("Mounts"):
            self.container["Mounts"] = [{"Source": body["HostConfig"]["Mounts"][0]["Source"],
                                        "Destination": "/run/pyp-backup", "RW": False}]
        return "b" * 64

    def run(self, *args, **kwargs):
        self.calls.append(args[0])
        if args[0] == "start":
            self.container["State"] = {"Status": "exited", "Running": False, "ExitCode": 0}
            if self.lost:
                raise TimeoutError("synthetic lost reply after commit")
            return json.dumps(self.output).encode()
        return b""


class OneoffTests(unittest.TestCase):
    def test_migration_has_private_stdin_no_mounts_ports_and_no_worker_signals(self):
        runtime, journal = Runtime({"schema": FINAL}), Journal()
        with patch.object(operation, "schema", return_value=FINAL):
            operation.oneoff(runtime, journal, "migration", "sha256:" + "c" * 64,
                             b'{"database_url":"synthetic-private"}', {"Id": "d" * 64})
        self.assertEqual(runtime.calls, ["create", "start", "rm"])
        self.assertEqual(journal.rows[-1]["event"], "migration_cleaned")
        config = runtime.container["HostConfig"]
        self.assertEqual(config["NetworkMode"], "container:" + "d" * 64)
        self.assertNotIn("Mounts", config)
        self.assertNotIn("PortBindings", config)
        self.assertNotIn("synthetic-private", json.dumps(journal.rows))

    def test_invalid_backup_is_retained_and_never_accepted(self):
        runtime, journal = Runtime({"archive_size_bytes": 0}), Journal()
        with patch.object(operation, "schema", return_value=START), self.assertRaisesRegex(Refusal, "backup_unverified"):
            operation.oneoff(runtime, journal, "backup", "sha256:" + "c" * 64, b"{}", {"Id": "d" * 64})
        self.assertNotIn("rm", runtime.calls)
        self.assertFalse(any(row["event"] == "backup_verified" for row in journal.rows))

    def test_lost_reply_after_commit_never_causes_retry_or_cleanup(self):
        runtime, journal = Runtime({"schema": FINAL}), Journal()
        runtime.lost = True
        with self.assertRaises(TimeoutError):
            operation.oneoff(runtime, journal, "migration", "sha256:" + "c" * 64, b"{}", {"Id": "d" * 64})
        self.assertEqual(runtime.calls, ["create", "start"])
        self.assertEqual(journal.rows[-1]["event"], "migration_start_intent")


if __name__ == "__main__":
    unittest.main()
