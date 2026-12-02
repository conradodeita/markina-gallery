"""Contratos do coordenador sem qualquer efeito em host, Docker ou banco."""
from copy import deepcopy

import pytest

from scripts.global_postgresql_backup_runtime import WRITERS
from scripts.global_postgresql_quiescence import QuiescenceError, quiesce_writers


class Harness:
    def __init__(self):
        self.expected = {
            role: {"container_id": f"{i:064x}", "image_id": "sha256:" + "a" * 64,
                   "configuration": "b" * 64}
            for i, role in enumerate(sorted(WRITERS), 1)
        }
        self.items = {role: {**value, "running": True, "healthy": True,
                             "graceful_handler": True, "restart_count": 0,
                             "exit_code": 0, "oom_killed": False}
                      for role, value in self.expected.items()}
        self.clock = 0.0
        self.signals = []
        self.sessions = 0
        self.finish = True

    def term(self, cid):
        role = next(role for role, value in self.expected.items() if value["container_id"] == cid)
        if role != "api":
            assert not self.items["api"]["running"], "API must finish before any consumer signal"
        self.signals.append(role)
        if self.finish:
            self.items[role]["running"] = False

    def sleep(self, seconds):
        self.clock += seconds

    def run(self, **override):
        options = {"observe": lambda: deepcopy(self.items), "verify_models": lambda _: True,
                   "send_term": self.term, "other_client_sessions": lambda: self.sessions,
                   "timeout_seconds": 3, "monotonic": lambda: self.clock, "sleep": self.sleep}
        options.update(override)
        return quiesce_writers(self.expected, **options)


def test_api_first_then_exact_consumers_and_sessions_without_authorizing_migration():
    h = Harness()
    result = h.run()
    assert h.signals == ["api", *sorted(WRITERS - {"api"})]
    assert result["status"] == "verified" and result["writers"] == sorted(WRITERS)
    assert result["migration_authorized"] is False
    assert result["bindings"] == h.expected


@pytest.mark.parametrize("role", sorted(WRITERS))
def test_missing_handler_prevents_every_signal(role):
    h = Harness()
    h.items[role]["graceful_handler"] = False
    with pytest.raises(QuiescenceError, match="precondition_missing"):
        h.run()
    assert h.signals == []


def test_unverified_models_never_signal():
    h = Harness()
    with pytest.raises(QuiescenceError, match="models_unverified"):
        h.run(verify_models=lambda _: None)
    assert h.signals == []


def test_timeout_never_kills_or_signals_consumers_after_api_timeout():
    h = Harness()
    h.finish = False
    with pytest.raises(QuiescenceError, match="timeout") as error:
        h.run()
    assert h.signals == ["api"]
    assert h.items["api"]["running"]
    assert error.value.receipt["signaled"] == ["api"]


@pytest.mark.parametrize("sessions", [1, -1, True, None, "0"])
def test_sessions_must_be_verified_integer_zero(sessions):
    h = Harness()
    h.sessions = sessions
    with pytest.raises(QuiescenceError, match="sessions_remain_or_unverified"):
        h.run()
    assert len(h.signals) == 6


@pytest.mark.parametrize("field,value", [
    ("configuration", "c" * 64), ("container_id", "f" * 64),
    ("restart_count", 1), ("oom_killed", True), ("exit_code", 137),
])
def test_changes_after_signal_block_later_phases(field, value):
    h = Harness()

    def signal(cid):
        h.term(cid)
        h.items["api"][field] = value

    with pytest.raises(QuiescenceError):
        h.run(send_term=signal)
    assert h.signals == ["api"]


def test_signal_error_is_sanitized_and_not_retried():
    h = Harness()

    def signal(_cid):
        raise RuntimeError("synthetic-secret-never-real")

    with pytest.raises(QuiescenceError) as error:
        h.run(send_term=signal)
    assert str(error.value) == "quiescence_boundary_failed"
    assert error.value.receipt["signaled"] == ["api"]
    assert "synthetic-secret" not in repr(error.value.receipt)


def test_model_validation_cannot_mutate_owned_baseline_or_skip_recheck():
    h = Harness()

    def verify(observed):
        observed.clear()
        h.items["face-index-worker"]["graceful_handler"] = False
        return True

    with pytest.raises(QuiescenceError, match="precondition_missing"):
        h.run(verify_models=verify)
    assert h.signals == []


def test_restart_after_session_check_prevents_success():
    h = Harness()

    def sessions():
        h.items["api"]["running"] = True
        return 0

    with pytest.raises(QuiescenceError, match="writer_restarted"):
        h.run(other_client_sessions=sessions)


def test_bad_scope_and_ambiguous_ids_fail_before_observation():
    h = Harness()
    h.expected["worker"]["container_id"] = h.expected["api"]["container_id"]
    with pytest.raises(QuiescenceError, match="binding_ambiguous"):
        h.run(observe=lambda: pytest.fail("must fail before observing"))


def test_backward_clock_refused():
    h = Harness()
    times = iter([10.0, 9.0])
    with pytest.raises(QuiescenceError, match="clock_invalid"):
        h.run(monotonic=lambda: next(times))


def test_restart_during_model_validation_is_not_blessed_as_new_baseline():
    h = Harness()

    def verify(_observed):
        h.items["api"]["restart_count"] += 1
        return True

    with pytest.raises(QuiescenceError, match="abnormal_exit"):
        h.run(verify_models=verify)
    assert not h.signals


def test_signal_that_returns_after_deadline_does_not_claim_quiescence():
    h = Harness()

    def signal(cid):
        h.term(cid)
        h.clock += 4

    with pytest.raises(QuiescenceError, match="timeout"):
        h.run(send_term=signal)
    assert h.signals == ["api"]


def test_consumer_timeout_preserves_running_work_without_retrying_signals():
    h = Harness()

    def signal(cid):
        h.term(cid)
        if h.signals[-1] == "api":
            h.finish = False

    with pytest.raises(QuiescenceError, match="timeout") as error:
        h.run(send_term=signal)
    assert h.signals == ["api", *sorted(WRITERS - {"api"})]
    assert len(set(error.value.receipt["signaled"])) == 6
    assert all(h.items[role]["running"] for role in WRITERS - {"api"})


def test_callback_cannot_smuggle_secret_using_coordinator_exception_type():
    h = Harness()

    def signal(_cid):
        raise QuiescenceError("synthetic-secret", ["untrusted-role"])

    with pytest.raises(QuiescenceError) as error:
        h.run(send_term=signal)
    assert error.value.receipt == {
        "status": "refused", "error_code": "quiescence_boundary_failed",
        "signaled": ["api"], "migration_authorized": False,
    }


def test_interruption_preserves_attempted_signal_receipt_without_more_actions():
    h = Harness()

    def signal(_cid):
        raise KeyboardInterrupt

    with pytest.raises(QuiescenceError, match="interrupted") as error:
        h.run(send_term=signal)
    assert error.value.receipt["signaled"] == ["api"]
    assert h.signals == []
