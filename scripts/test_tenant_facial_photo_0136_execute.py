"""Observable release ordering and refusal/recovery contracts, without a real host."""

import copy
import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from scripts import tenant_facial_photo_0136_execute as execute
from scripts import tenant_facial_photo_0136_inventory as inventory
from scripts import tenant_facial_photo_0136_runtime as host
from scripts.tenant_facial_photo_0136_contract import (
    FINAL,
    MARKER,
    ROLES,
    START,
    Refusal,
    digest,
)
from scripts.test_tenant_facial_photo_0136_inventory import items_fixture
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


class InventoryCutoverRuntime(CutoverRuntime):
    """Keep real inventory/candidate checks; substitute only host effects."""

    revalidate = host.Runtime.revalidate
    verify_candidate = host.Runtime.verify_candidate

    def __init__(self):
        super().__init__()
        self.items = items_fixture()
        self.manifest = {"images": {role: {"image": "sha256:" + digit * 64}
                                    for role, digit in zip(ROLES, ("d", "e"))}}
        self.plan, _, _ = self.collect(self.manifest)
        self.release = digest(self.plan)
        self.approval = SimpleNamespace(selection={"release": self.release})
        self.after_backup = lambda: None

    def collect(self, manifest, exclude=()):
        selected = inventory.selected_runtime(self.items)
        plan = inventory.project(self.items, selected, self.revision, manifest, exclude)
        plan["networks"] = {role: host.networks(selected[role]) for role in ROLES}
        return plan, selected, {}

    def inspect(self, identity):
        return self.items[identity]

    def prepare_candidate(self, role, plan, original, manifest, journal):
        self.prepared.append(role)
        item = copy.deepcopy(original)
        identity = ("b" if role == "api" else "c") * 64
        item.update(Id=identity, Image=manifest["images"][role]["image"],
                    Name="/" + host.name(role, self.release, "staged"))
        item["Config"]["Labels"][MARKER] = self.release
        item["State"].update(Status="created", Running=False)
        self.items[identity] = item
        return identity

    def backup(self, *args):
        result = super().backup(*args)
        self.after_backup()
        return result


class InventoryCutoverTests(unittest.TestCase):
    def publish(self, runtime):
        journal = Journal()
        journal.begin = lambda plan: journal.record("prepared", plan)
        return execute.publish(runtime, runtime.manifest, runtime.release, journal)

    def test_staged_candidates_survive_backup_revalidation_and_expand_before_cutover(self):
        runtime = InventoryCutoverRuntime()
        receipt = self.publish(runtime)
        self.assertEqual(receipt["status"], "published_verified")
        self.assertEqual(receipt["peers_count"], 7)
        self.assertEqual(runtime.calls.count("migration"), 1)
        self.assertEqual(runtime.activated, ["api", "web"])

    def test_peer_drift_and_extra_candidate_after_backup_still_prevent_migration(self):
        for extra in (False, True):
            with self.subTest(extra_candidate=extra):
                runtime = InventoryCutoverRuntime()

                def drift(runtime=runtime, extra=extra):
                    if extra:
                        item = copy.deepcopy(runtime.items["b" * 64])
                        item.update(Id="f" * 64, Name="/unknown-staged-api")
                        runtime.items[item["Id"]] = item
                    else:
                        selected = inventory.selected_runtime(runtime.items)
                        selected["face-search-worker"]["HostConfig"]["Memory"] += 1

                runtime.after_backup = drift
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(Refusal, "inventory_changed"):
                    self.publish(runtime)
                self.assertNotIn("migration", runtime.calls)
                self.assertEqual(runtime.activated, [])

    def test_changed_staged_candidate_after_backup_is_never_hidden_as_an_exclusion(self):
        changes = {
            "image": lambda item: item.update(Image="sha256:" + "f" * 64),
            "name": lambda item: item.update(Name="/unapproved-candidate"),
            "marker": lambda item: item["Config"]["Labels"].update({MARKER: "f" * 64}),
            "configuration": lambda item: item["HostConfig"].update(Memory=1),
            "network": lambda item: item["NetworkSettings"].update(Networks={}),
            "state": lambda item: item["State"].update(Status="running", Running=True),
        }
        for field, change in changes.items():
            with self.subTest(field=field):
                runtime = InventoryCutoverRuntime()
                runtime.after_backup = lambda change=change, runtime=runtime: change(runtime.items["b" * 64])
                with self.assertRaisesRegex(Refusal, "candidate_changed|candidate_started_early"):
                    self.publish(runtime)
                self.assertNotIn("migration", runtime.calls)
                self.assertEqual(runtime.activated, [])


if __name__ == "__main__":
    unittest.main()
