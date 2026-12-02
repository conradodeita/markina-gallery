"""Contratos da sequência inicial; nenhum comando ou processo real."""
from copy import deepcopy

import pytest

from scripts.global_postgresql_initial_quiescence import (
    LEGACY,
    PRODUCERS,
    InitialQuiescenceError,
    quiesce_initial_legacy_writers,
)
from scripts.global_postgresql_legacy_preview import LEGACY_IMAGE
from scripts.global_postgresql_quiescence import QuiescenceError, quiesce_writers
from scripts.test_global_postgresql_quiescence import Harness


class InitialHarness(Harness):
    def __init__(self):
        super().__init__()
        self.expected[LEGACY]["image_id"] = LEGACY_IMAGE
        self.items[LEGACY].update(image_id=LEGACY_IMAGE, graceful_handler=False)
        self.maintenance = True
        self.count = 0
        self.queue = 0
        self.transactions = 0
        self.models_seen = None

    def interrupt(self, cid):
        assert cid == self.expected[LEGACY]["container_id"]
        assert all(not self.items[role]["running"] for role in PRODUCERS)
        assert self.queue == self.transactions == 0
        self.signals.append(LEGACY)
        self.items[LEGACY].update(running=False, exit_code=130)

    def verify(self, items):
        self.models_seen = items
        return True

    def counts(self):
        self.count += 1
        return {"queued_or_processing": self.queue, "open_transactions": self.transactions,
                "other_client_sessions": self.sessions}

    def run(self, **overrides):
        args = {"observe": lambda: deepcopy(self.items), "verify_models": self.verify,
                "maintenance_verified": lambda: self.maintenance, "database_counts": self.counts,
                "send_term": self.term, "send_int": self.interrupt, "timeout_seconds": 3,
                "monotonic": lambda: self.clock, "sleep": self.sleep}
        return quiesce_initial_legacy_writers(self.expected, **(args | overrides))


def test_real_coordinators_stop_api_then_four_then_idle_legacy_and_sessions():
    h = InitialHarness()
    result = h.run()
    assert h.signals == ["api", *sorted(PRODUCERS - {"api"}), LEGACY]
    assert set(h.models_seen) == set(h.expected)
    assert h.models_seen[LEGACY]["graceful_handler"] is False
    assert result["status"] == "verified" and result["other_client_sessions"] == 0
    assert result["migration_authorized"] is False
    assert result["legacy_signal_attempted"] is True


def test_queue_and_transaction_drain_before_single_interrupt():
    h = InitialHarness()
    h.queue = h.transactions = 1

    def sleep(seconds):
        assert h.signals == ["api", *sorted(PRODUCERS - {"api"})]
        h.sleep(seconds)
        h.queue = h.transactions = 0
    h.run(sleep=sleep)
    assert h.clock == 1 and h.signals.count(LEGACY) == 1


@pytest.mark.parametrize("change", [
    lambda h: setattr(h, "maintenance", False),
    lambda h: h.expected[LEGACY].update(image_id="sha256:" + "f" * 64),
    lambda h: h.expected[LEGACY].update(configuration="invalid"),
    lambda h: h.items[LEGACY].update(graceful_handler=True),
    lambda h: h.items[LEGACY].update(healthy=False),
    lambda h: h.items["worker"].update(graceful_handler=False),
])
def test_initial_missing_evidence_never_sends_a_signal(change):
    h = InitialHarness()
    change(h)
    with pytest.raises(InitialQuiescenceError):
        h.run()
    assert h.signals == []


@pytest.mark.parametrize("change", [
    lambda h: setattr(h, "maintenance", False),
    lambda h: h.items[LEGACY].update(restart_count=1),
    lambda h: h.items[LEGACY].update(configuration="f" * 64),
])
def test_loss_after_api_stop_prevents_consumers_and_legacy(change):
    h = InitialHarness()

    def term(cid):
        h.term(cid)
        change(h)
    with pytest.raises(InitialQuiescenceError) as error:
        h.run(send_term=term)
    assert h.signals == ["api"]
    assert error.value.receipt["signaled"] == ["api"]
    assert error.value.receipt["legacy_signal_attempted"] is False


def test_sessions_are_checked_only_after_legacy_exit_and_never_faked_zero():
    h = InitialHarness()

    def counts():
        result = h.counts()
        # The legacy connection is legitimate until its real exit.
        result["other_client_sessions"] = 1 if h.items[LEGACY]["running"] else 0
        return result
    assert h.run(database_counts=counts)["status"] == "verified"
    h = InitialHarness()
    h.sessions = 1
    with pytest.raises(InitialQuiescenceError, match="final_state") as error:
        h.run()
    assert error.value.receipt["legacy_signal_attempted"] is True
    assert len(h.signals) == 6


def test_failed_signal_is_uncertain_and_never_repeated():
    h = InitialHarness()

    def lost(_cid):
        raise RuntimeError("synthetic-private-value")
    with pytest.raises(InitialQuiescenceError) as error:
        h.run(send_int=lost)
    assert error.value.receipt["legacy_signal_attempted"] is True
    assert LEGACY not in h.signals
    assert "synthetic-private-value" not in str(error.value)


def test_idle_timeout_preserves_five_stopped_and_does_not_interrupt_legacy():
    h = InitialHarness()
    h.queue = 1
    with pytest.raises(InitialQuiescenceError) as error:
        h.run()
    assert h.signals == ["api", *sorted(PRODUCERS - {"api"})]
    assert h.items[LEGACY]["running"] is True
    assert error.value.receipt["component_code"] == "legacy_preview_idle_timeout"
    assert error.value.receipt["legacy_signal_attempted"] is False


def test_producer_reappearance_after_interrupt_refuses_without_another_signal():
    h = InitialHarness()

    def interrupt(cid):
        h.interrupt(cid)
        h.items["worker"]["running"] = True
    with pytest.raises(InitialQuiescenceError) as error:
        h.run(send_int=interrupt)
    assert error.value.receipt["legacy_signal_attempted"] is True
    assert h.signals.count(LEGACY) == 1


def test_normal_public_contract_still_rejects_legacy_without_handler():
    h = InitialHarness()
    with pytest.raises(QuiescenceError, match="precondition_missing"):
        quiesce_writers(h.expected, observe=lambda: deepcopy(h.items), verify_models=lambda _: True,
                       send_term=h.term, other_client_sessions=lambda: 0,
                       timeout_seconds=3, monotonic=lambda: h.clock, sleep=h.sleep)
    assert h.signals == []


def test_counts_boolean_is_not_proof_and_callback_exceptions_stay_private():
    h = InitialHarness()
    with pytest.raises(InitialQuiescenceError):
        h.run(database_counts=lambda: {"queued_or_processing": False,
                                      "open_transactions": 0, "other_client_sessions": 0})
    assert LEGACY not in h.signals
