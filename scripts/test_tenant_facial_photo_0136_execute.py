"""Observable release ordering and refusal/recovery contracts, without a real host."""

import unittest

from scripts import tenant_facial_photo_0136_execute as execute
from scripts.tenant_facial_photo_0136_contract import FINAL, START, Refusal, digest
from scripts.test_tenant_facial_photo_0136_oneoff import Journal


class ExpansionRuntime:
    def __init__(self, schema=START):
        self.revision, self.calls, self.proven, self.bad_backup = schema, [], False, False

    def schema(self):
        return self.revision

    def assert_expanded(self):
        if self.revision != FINAL:
            raise Refusal("invalid expansion")

    def proven_expansion(self):
        return self.proven

    def assert_originals(self, plan):
        self.calls.append("originals")

    def backup(self, *args):
        self.calls.append("backup")
        if self.bad_backup:
            return {}
        return {"snapshot_id": "a" * 64, "archive_sha256": "b" * 64,
                "archive_size_bytes": 1024, "validated_at": "synthetic"}

    def revalidate(self, *args):
        self.calls.append("revalidate")

    def migrate(self, *args):
        self.calls.append("migration")
        self.revision = FINAL


class ExpansionTests(unittest.TestCase):
    def test_backup_and_inventory_precede_single_expansion(self):
        runtime, journal = ExpansionRuntime(), Journal()
        execute.expand(runtime, {"schema": START}, {}, {}, journal)
        self.assertEqual(runtime.calls, ["originals", "backup", "revalidate", "migration", "originals"])
        self.assertEqual(journal.rows[-1]["event"], "expansion_verified")

    def test_bad_backup_or_schema_prevents_ddl(self):
        runtime = ExpansionRuntime()
        runtime.bad_backup = True
        with self.assertRaisesRegex(Refusal, "backup_unverified"):
            execute.expand(runtime, {"schema": START}, {}, {}, Journal())
        self.assertNotIn("migration", runtime.calls)
        runtime = ExpansionRuntime("unknown")
        with self.assertRaisesRegex(Refusal, "initial_schema_changed"):
            execute.expand(runtime, {"schema": START}, {}, {}, Journal())
        self.assertEqual(runtime.calls, [])

    def test_verified_expansion_resume_does_not_reapply_ddl(self):
        runtime = ExpansionRuntime(FINAL)
        with self.assertRaisesRegex(Refusal, "provenance_missing"):
            execute.expand(runtime, {"schema": FINAL}, {}, {}, Journal())
        runtime.proven = True
        journal = Journal()
        execute.expand(runtime, {"schema": FINAL}, {}, {}, journal)
        self.assertEqual(runtime.calls, [])
        self.assertEqual(journal.rows[-1]["event"], "expansion_already_verified")


class CutoverRuntime(ExpansionRuntime):
    def __init__(self):
        super().__init__()
        self.plan = {"schema": START, "peers_count": 7, "roles": {role: {"id": role + "-old"}
                                                                    for role in ("api", "web")}}
        self.prepared, self.activated = [], []
        self.fail = None

    def check(self):
        pass

    def collect(self, manifest):
        return self.plan, {"api": {}, "web": {}}, {}

    def assert_no_pending_journal(self):
        pass

    def prepare_candidate(self, role, *args):
        self.prepared.append(role)
        return role + "-new"

    def activate(self, role, *args):
        if self.prepared != ["api", "web"] or self.revision != FINAL:
            raise AssertionError("active service touched before candidates and expansion")
        self.activated.append(role)
        if self.fail == role:
            raise Refusal("synthetic candidate unhealthy")

    def assert_peers(self, *args):
        pass

    def finish(self, *args, **kwargs):
        self.calls.append("finish")


class CutoverTests(unittest.TestCase):
    def test_both_candidates_prepared_before_ddl_and_only_api_web_activate(self):
        runtime, journal = CutoverRuntime(), Journal()
        journal.begin = lambda plan: journal.record("prepared", plan)
        receipt = execute.publish(runtime, {}, digest(runtime.plan), journal)
        self.assertEqual(runtime.activated, ["api", "web"])
        self.assertEqual(receipt["status"], "published_verified")
        self.assertEqual(receipt["schema"], FINAL)

    def test_candidate_failure_preserves_expanded_schema_without_auto_rollback(self):
        runtime, journal = CutoverRuntime(), Journal()
        journal.begin = lambda plan: journal.record("prepared", plan)
        runtime.fail = "api"
        with self.assertRaisesRegex(Refusal, "unhealthy"):
            execute.publish(runtime, {}, digest(runtime.plan), journal)
        self.assertEqual(runtime.revision, FINAL)
        self.assertEqual(runtime.activated, ["api"])
        self.assertNotIn("finish", runtime.calls)
        self.assertFalse(any(row["event"] == "published_verified" for row in journal.rows))


if __name__ == "__main__":
    unittest.main()
