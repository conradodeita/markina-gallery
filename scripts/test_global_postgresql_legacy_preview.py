from copy import deepcopy

import pytest

from scripts.global_postgresql_backup_runtime import WRITERS
from scripts.global_postgresql_legacy_preview import (
    LEGACY_IMAGE,
    LegacyTransitionError,
    transition_legacy_preview,
    validate_legacy_preview_idle,
)


def arguments():
    binding = {"container_id": "a" * 64, "image_id": "sha256:" + "b" * 64,
               "configuration": "c" * 64}
    return {"maintenance": True, "stopped": WRITERS - {"preview-adjustment-worker"},
                "expected": binding, "observed": {**binding, "running": True, "healthy": True},
                "queued_or_processing": 0, "open_transactions": 0}


def test_idle_only_allows_protected_recheck():
    result = validate_legacy_preview_idle(**arguments())
    assert result == {"status": "eligible_for_protected_recheck", "signal_sent": False,
                      "deployment_authorized": False}


@pytest.mark.parametrize("field,value", [
    ("maintenance", False), ("stopped", frozenset()),
    ("queued_or_processing", 1), ("queued_or_processing", True),
    ("open_transactions", 1), ("open_transactions", None),
    ("expected", {}), ("observed", {}),
])
def test_incomplete_or_active_state_refused(field, value):
    values = arguments()
    values[field] = value
    with pytest.raises(ValueError, match="^legacy_preview_idle_unverified$"):
        validate_legacy_preview_idle(**values)


class Harness:
    def __init__(self):
        values = arguments()
        self.expected = {**values.pop("expected"), "image_id": LEGACY_IMAGE}
        values["observed"] = {**self.expected, "running": True, "healthy": True,
                              "restart_count": 0, "oom_killed": False, "exit_code": 0}
        self.values = values
        self.clock = 0.0
        self.signals = []

    def observe(self):
        return deepcopy(self.values)

    def signal(self, cid):
        self.signals.append(cid)
        self.values["observed"].update(running=False, healthy=False, exit_code=130)

    def sleep(self, seconds):
        self.clock += seconds

    def run(self, **override):
        opts = {"expected": self.expected, "observe": self.observe, "send_int": self.signal,
                "monotonic": lambda: self.clock, "sleep": self.sleep, "timeout_seconds": 3}
        opts.update(override)
        return transition_legacy_preview(**opts)


def test_transition_only_sends_one_signal_and_does_not_authorize_migration():
    h = Harness()
    result = h.run()
    assert h.signals == [h.expected["container_id"]]
    assert result["status"] == "legacy_preview_stopped"
    assert result["migration_authorized"] is False


@pytest.mark.parametrize("field,value", [
    ("maintenance", False), ("stopped", frozenset()),
    ("queued_or_processing", 1), ("open_transactions", 1),
    ("queued_or_processing", True), ("open_transactions", -1),
])
def test_transition_never_signals_without_idle_proof(field, value):
    h = Harness()
    h.values[field] = value
    with pytest.raises(LegacyTransitionError):
        h.run()
    assert not h.signals


def test_work_reappearing_in_final_check_returns_to_wait():
    h = Harness()
    calls = 0

    def observe():
        nonlocal calls
        calls += 1
        value = h.observe()
        if calls == 2:
            value["queued_or_processing"] = 1
        return value

    h.run(observe=observe)
    assert calls >= 5 and h.clock >= 1
    assert len(h.signals) == 1


@pytest.mark.parametrize("field,value", [
    ("exit_code", 0), ("exit_code", 137), ("oom_killed", True),
    ("restart_count", 1), ("configuration", "d" * 64),
])
def test_abnormal_exit_or_drift_never_returns_success(field, value):
    h = Harness()

    def signal(cid):
        h.signal(cid)
        h.values["observed"][field] = value

    with pytest.raises(LegacyTransitionError) as error:
        h.run(send_int=signal)
    assert error.value.receipt["signal_attempted"] is True
    assert len(h.signals) == 1


def test_exit_timeout_never_repeats_signal_or_kills():
    h = Harness()
    with pytest.raises(LegacyTransitionError, match="exit_timeout"):
        h.run(send_int=lambda cid: h.signals.append(cid))
    assert len(h.signals) == 1 and h.values["observed"]["running"]


def test_boundary_failure_does_not_leak_private_details():
    h = Harness()

    def signal(_cid):
        raise LegacyTransitionError("synthetic-secret", False)

    with pytest.raises(LegacyTransitionError) as error:
        h.run(send_int=signal)
    assert error.value.receipt["error_code"] == "legacy_preview_boundary_failed"
    assert error.value.receipt["signal_attempted"] is True


def test_another_image_cannot_use_legacy_exception():
    h = Harness()
    h.expected["image_id"] = "sha256:" + "e" * 64
    with pytest.raises(LegacyTransitionError, match="scope_invalid"):
        h.run()
    assert not h.signals
