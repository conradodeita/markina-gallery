"""Pré-condição pura; não autentica observações nem executa a transição."""
import math
import re
from copy import deepcopy

from scripts.global_postgresql_backup_runtime import WRITERS

LEGACY_IMAGE = "sha256:4543cd64f29b037fe1cae2a9c7ab546030aba3d19742e8d0a494f6b34eae30f8"


def validate_legacy_preview_idle(*, maintenance, stopped, expected, observed,
                                 queued_or_processing, open_transactions):
    if (maintenance is not True or not isinstance(stopped, (set, frozenset))
            or stopped != WRITERS - {"preview-adjustment-worker"}
            or not isinstance(expected, dict)
            or set(expected) != {"container_id", "image_id", "configuration"}
            or any(not isinstance(v, str) for v in expected.values())
            or not re.fullmatch(r"[a-f0-9]{64}", expected["container_id"])
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", expected["image_id"])
            or not re.fullmatch(r"[a-f0-9]{64}", expected["configuration"])
            or not isinstance(observed, dict)
            or any(observed.get(k) != v for k, v in expected.items())
            or observed.get("running") is not True
            or observed.get("healthy") is not True
            or type(queued_or_processing) is not int or queued_or_processing != 0
            or type(open_transactions) is not int or open_transactions != 0):
        raise ValueError("legacy_preview_idle_unverified")
    return {"status": "eligible_for_protected_recheck", "signal_sent": False,
            "deployment_authorized": False}


class LegacyTransitionError(ValueError):
    def __init__(self, code, attempted):
        self.receipt = {"status": "refused", "error_code": code,
                        "signal_attempted": attempted, "migration_authorized": False}
        super().__init__(code)


def transition_legacy_preview(*, expected, observe, send_int, monotonic, sleep,
                              timeout_seconds):
    """Local orchestration only. Caller owns shared lock and protected evidence."""
    attempted = False
    baseline_restart = None
    previous_time = None

    def refuse(code):
        raise LegacyTransitionError(code, attempted)

    def invoke(callback, *args):
        try:
            return callback(*args)
        except Exception:  # noqa: BLE001 - callbacks may carry private diagnostics
            raise LegacyTransitionError("legacy_preview_boundary_failed", attempted) from None

    def now():
        nonlocal previous_time
        value = invoke(monotonic)
        if (type(value) not in (int, float) or not math.isfinite(value)
                or (previous_time is not None and value < previous_time)):
            refuse("legacy_preview_clock_invalid")
        previous_time = value
        return value

    def read():
        nonlocal baseline_restart
        data = deepcopy(invoke(observe))
        if not isinstance(data, dict):
            refuse("legacy_preview_observation_invalid")
        if (data.get("maintenance") is not True
                or not isinstance(data.get("stopped"), (set, frozenset))
                or data["stopped"] != WRITERS - {"preview-adjustment-worker"}):
            refuse("legacy_preview_producers_or_maintenance_unverified")
        item = data.get("observed")
        if (not isinstance(item, dict)
                or any(item.get(k) != v for k, v in expected.items())):
            refuse("legacy_preview_runtime_changed")
        if (type(item.get("running")) is not bool
                or type(item.get("healthy")) is not bool
                or item.get("oom_killed") is not False
                or type(item.get("restart_count")) is not int or item["restart_count"] < 0):
            refuse("legacy_preview_state_invalid")
        if baseline_restart is None:
            baseline_restart = item["restart_count"]
        if item["restart_count"] != baseline_restart:
            refuse("legacy_preview_restarted")
        for field in ("queued_or_processing", "open_transactions"):
            if type(data.get(field)) is not int or data[field] < 0:
                refuse("legacy_preview_counts_unverified")
        if not attempted and (not item["running"] or not item["healthy"]):
            refuse("legacy_preview_not_running_healthy")
        return data

    def idle(data):
        return data["queued_or_processing"] == data["open_transactions"] == 0

    try:
        expected = deepcopy(expected)
        if (not isinstance(expected, dict)
                or set(expected) != {"container_id", "image_id", "configuration"}
                or expected.get("image_id") != LEGACY_IMAGE
                or not isinstance(expected.get("container_id"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", expected["container_id"])
                or not isinstance(expected.get("configuration"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", expected["configuration"])
                or type(timeout_seconds) is not int or not 0 < timeout_seconds <= 1800):
            refuse("legacy_preview_scope_invalid")
        deadline = now() + timeout_seconds
        while True:
            data = read()
            if now() >= deadline:
                refuse("legacy_preview_idle_timeout")
            if idle(data):
                # A second fresh observation must still satisfy the existing guard.
                data = read()
                if idle(data):
                    validate_legacy_preview_idle(expected=expected, **{
                        key: data[key] for key in ("maintenance", "stopped", "observed",
                                                  "queued_or_processing", "open_transactions")
                    })
                    if now() >= deadline:
                        refuse("legacy_preview_idle_timeout")
                    break
            invoke(sleep, min(1.0, max(0.0, deadline - now())))
        attempted = True
        deadline = now() + timeout_seconds
        invoke(send_int, expected["container_id"])
        while True:
            data = read()
            if now() >= deadline:
                refuse("legacy_preview_exit_timeout")
            if not idle(data):
                refuse("legacy_preview_work_reappeared_after_signal")
            item = data["observed"]
            if not item["running"]:
                if type(item.get("exit_code")) is not int or item["exit_code"] != 130:
                    refuse("legacy_preview_unexpected_exit")
                return {"status": "legacy_preview_stopped", "signal_attempted": True,
                        "exit_code": 130, "binding": expected, "migration_authorized": False}
            invoke(sleep, min(1.0, max(0.0, deadline - now())))
    except LegacyTransitionError:
        raise
    except (KeyboardInterrupt, SystemExit):
        raise LegacyTransitionError("legacy_preview_interrupted", attempted) from None
    except Exception:  # noqa: BLE001 - all private errors stay inside the boundary
        raise LegacyTransitionError("legacy_preview_transition_failed", attempted) from None
