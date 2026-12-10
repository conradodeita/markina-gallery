"""Identity and preference checks prevent unsafe recovery to the legacy API."""

import copy
import unittest

from scripts import tenant_facial_photo_0136_execute as execute
from scripts import tenant_facial_photo_0136_inventory as inventory
from scripts import tenant_facial_photo_0136_runtime as adapter
from scripts.tenant_facial_photo_0136_contract import (
    FINAL,
    MARKER,
    PRODUCT,
    START,
    Refusal,
    digest,
)
from scripts.test_tenant_facial_photo_0136_inventory import items_fixture


class Journal:
    def __init__(self, rows):
        self.rows = rows
        self.fingerprint = digest(rows[0]["detail"])

    def read(self):
        return self.rows

    def record(self, event, detail=None):
        self.rows.append({"event": event, "detail": detail})


class RecoveryRuntime(adapter.Runtime):
    def __init__(self):
        self.data = items_fixture()
        self.support, self.recovery_transient, self.calls = PRODUCT, [], []
        self.restricted = [0, 0]

    def check(self):
        pass

    def items(self):
        return self.data

    def inspect(self, identity):
        return self.data[identity]

    def schema(self):
        return FINAL

    def assert_expanded(self):
        pass  # Database shape is exercised against real PostgreSQL in migration tests.

    def restricted_tenants(self):
        return self.restricted.pop(0) if len(self.restricted) > 1 else self.restricted[0]

    def stop_candidate(self, role, candidate, plan, journal):
        self.calls.append("stop_" + role)

    def resume_candidate(self, role, *args):
        self.calls.append("resume_" + role)

    def restore(self, role, *args):
        self.calls.append("restore_" + role)

    def finish(self, *args, **kwargs):
        self.calls.append("finish")


def fixture():
    runtime = RecoveryRuntime()
    selected = inventory.selected_runtime(runtime.data)
    runtime.manifest = {"profile": "tenant-facial-photo-0136-v1", "product": PRODUCT, "support": PRODUCT,
                        "images": {role: {"base": selected[role]["Image"], "image": "sha256:" + char * 64,
                                          "proof": "e" * 64} for role, char in (("api", "c"), ("web", "d"))}}
    plan = inventory.project(runtime.data, selected, START, runtime.manifest)
    plan.update(support=PRODUCT, networks={role: adapter.networks(selected[role]) for role in ("api", "web")})
    journal = Journal([{"event": "prepared", "detail": plan}])
    for event in ("backup_verified", "migration_verified"):
        journal.record(event, {})
    old = selected["api"]
    new = copy.deepcopy(old)
    new.update(Id="f" * 64, Image=runtime.manifest["images"]["api"]["image"])
    new["Config"]["Labels"][MARKER] = journal.fingerprint
    old["Name"] = "/" + adapter.name("api", journal.fingerprint, "retained")
    old["State"].update(Running=False, Status="exited")
    runtime.data[new["Id"]] = new
    journal.record("api_create_intent", adapter.name("api", journal.fingerprint, "staged"))
    journal.record("api_candidate", new["Id"])
    return runtime, journal


class RecoveryTests(unittest.TestCase):
    def test_recovery_restores_only_pair_and_keeps_schema(self):
        runtime, journal = fixture()
        proof, _, _ = runtime.recovery_inventory(journal)
        receipt = execute.recover(runtime, journal, digest(proof))
        self.assertEqual(runtime.calls, ["stop_api", "restore_api", "restore_web", "finish"])
        self.assertEqual(receipt["schema"], FINAL)

    def test_restricted_preference_blocks_before_any_service_effect(self):
        runtime, journal = fixture()
        runtime.restricted = [1]
        proof, _, _ = runtime.recovery_inventory(journal)
        with self.assertRaisesRegex(Refusal, "restricted_preferences"):
            execute.recover(runtime, journal, digest(proof))
        self.assertEqual(runtime.calls, [])

    def test_preference_saved_during_graceful_stop_resumes_new_api(self):
        runtime, journal = fixture()
        proof, _, _ = runtime.recovery_inventory(journal)
        runtime.restricted = [0, 1]
        with self.assertRaisesRegex(Refusal, "preferences_changed"):
            execute.recover(runtime, journal, digest(proof))
        self.assertEqual(runtime.calls, ["stop_api", "resume_api"])

    def test_original_drift_and_candidate_identity_loss_fail_closed(self):
        runtime, journal = fixture()
        old = runtime.data[journal.rows[0]["detail"]["roles"]["api"]["id"]]
        old["HostConfig"]["Memory"] += 1
        with self.assertRaisesRegex(Refusal, "configuration_changed"):
            runtime.recovery_inventory(journal)
        runtime, journal = fixture()
        runtime.data.pop("f" * 64)
        with self.assertRaisesRegex(Refusal, "candidate_identity_unknown"):
            runtime.recovery_inventory(journal)

    def test_lost_create_reply_discovers_only_exact_owned_candidate(self):
        runtime, journal = fixture()
        journal.rows = [row for row in journal.rows if row["event"] != "api_candidate"]
        proof, _, candidates = runtime.recovery_inventory(journal)
        self.assertEqual(candidates, {"api": "f" * 64})
        self.assertEqual(proof["schema"], FINAL)
        self.assertEqual(runtime.calls, [])


if __name__ == "__main__":
    unittest.main()
