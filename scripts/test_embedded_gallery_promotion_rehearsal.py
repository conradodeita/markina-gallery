import unittest

from scripts.embedded_gallery_promotion_rehearsal import (
    PREVIOUS,
    TARGET,
    Evidence,
    RehearsalRefused,
    rehearse,
)


class HostFixture:
    def __init__(self, failure=None, migration_revision=TARGET):
        self.revision = PREVIOUS
        self.failure = failure
        self.migration_revision = migration_revision
        self.events = []
        self.quiesced = False
        self.traffic_open = True

    def perform(self, event):
        self.events.append(event)
        if event == self.failure:
            raise RuntimeError("falha sintética")

    def inventory_fingerprint(self):
        return "a" * 64

    def schema(self):
        return self.revision

    def verify_package_and_recovery(self):
        self.perform("approval_verified")

    def stage_without_traffic(self):
        self.perform("staged")

    def isolate_traffic(self):
        self.perform("isolated")
        self.traffic_open = False

    def traffic_isolated(self):
        return not self.traffic_open

    def drain_writers(self):
        self.perform("drained")
        self.quiesced = True

    def writers_stopped(self):
        return self.quiesced

    def expand_schema(self, before, after):
        assert before == self.revision and after == TARGET and self.quiesced and not self.traffic_open
        self.revision = self.migration_revision
        self.perform("expanded")

    def verify_schema_expansion(self):
        self.perform("schema_verified")

    def promote(self, service):
        assert self.revision == TARGET and not self.traffic_open
        self.perform(service)

    def verify_candidate(self):
        self.perform("candidate_checked")

    def restore_previous_runtime(self, revision):
        assert not self.traffic_open and revision == self.revision
        self.perform(f"restored:{revision}")

    def verify_previous_runtime(self, revision):
        assert revision == self.revision
        self.perform("previous_checked")

    def open_traffic(self):
        self.traffic_open = True
        self.perform("opened")


class PromotionRehearsalTest(unittest.TestCase):
    def test_orders_writes_before_traffic(self):
        host = HostFixture()
        journal = []
        self.assertEqual(rehearse(host, Evidence("a" * 64, True), journal.append), "candidate_verified")
        self.assertEqual(host.events, [
            "approval_verified", "staged", "isolated", "drained", "expanded", "schema_verified",
            "api", "worker", "web", "proxy", "candidate_checked", "opened",
        ])
        self.assertEqual(journal[-1], "candidate_verified")

    def test_inventory_drift_has_no_effects(self):
        host = HostFixture()
        with self.assertRaisesRegex(RehearsalRefused, "baseline_changed"):
            rehearse(host, Evidence("b" * 64, True), [].append)
        self.assertEqual(host.events, [])

    def test_drain_failure_never_runs_migration(self):
        host = HostFixture("drained")
        self.assertEqual(rehearse(host, Evidence("a" * 64, False), [].append), "restored_previous_runtime")
        self.assertNotIn("expanded", host.events)
        self.assertIn(f"restored:{PREVIOUS}", host.events)

    def test_expanded_schema_requires_compatible_images_for_reversal(self):
        for compatible in (False, True):
            with self.subTest(compatible=compatible):
                host = HostFixture("worker")
                expected = "restored_previous_runtime" if compatible else "recovery_required"
                self.assertEqual(rehearse(host, Evidence("a" * 64, compatible), [].append), expected)
                self.assertEqual(host.revision, TARGET)
                self.assertEqual(host.traffic_open, compatible)

    def test_ambiguous_migration_refuses_reversal(self):
        host = HostFixture("expanded", migration_revision="unexpected")
        self.assertEqual(rehearse(host, Evidence("a" * 64, True), [].append), "recovery_required")
        self.assertFalse(host.traffic_open)

    def test_migration_error_after_commit_preserves_target_on_reversal(self):
        host = HostFixture("expanded")
        self.assertEqual(rehearse(host, Evidence("a" * 64, True), [].append), "restored_previous_runtime")
        self.assertIn(f"restored:{TARGET}", host.events)

    def test_refuses_restoration_when_isolation_fails(self):
        host = HostFixture("isolated")
        self.assertEqual(rehearse(host, Evidence("a" * 64, True), [].append), "recovery_required")
        self.assertNotIn("drained", host.events)
        self.assertNotIn(f"restored:{PREVIOUS}", host.events)

    def test_target_revision_alone_is_not_enough_for_restoration(self):
        host = HostFixture("schema_verified")
        self.assertEqual(rehearse(host, Evidence("a" * 64, True), [].append), "recovery_required")
        self.assertFalse(host.traffic_open)
