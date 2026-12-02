"""Coordenador local B1 com fronteiras explícitas; não executa comandos remotos."""
from __future__ import annotations

import math
import re
from collections.abc import Callable
from copy import deepcopy

from scripts.global_postgresql_backup_runtime import WRITERS


class QuiescenceError(ValueError):
    """Only sanitized receipt data; no callback exception is propagated."""

    def __init__(self, code: str, signaled: list[str]):
        self.receipt = {"status": "refused", "error_code": code,
                        "signaled": list(signaled), "migration_authorized": False}
        super().__init__(code)


def quiesce_writers(
    expected: dict, *, observe: Callable[[], dict], verify_models: Callable[[dict], bool],
    send_term: Callable[[str], None], other_client_sessions: Callable[[], int],
    timeout_seconds: int, monotonic: Callable[[], float], sleep: Callable[[float], None],
) -> dict:
    """Normal contract: all six writers require graceful handlers and exit0."""
    return _quiesce_roles(
        expected, roles=WRITERS, observe=observe, verify_models=verify_models,
        send_term=send_term, other_client_sessions=other_client_sessions,
        timeout_seconds=timeout_seconds, monotonic=monotonic, sleep=sleep,
    )


def _quiesce_roles(
    expected: dict, *, roles, observe, verify_models, send_term, other_client_sessions,
    timeout_seconds, monotonic, sleep,
) -> dict:
    """Caller must hold release lock, authenticate inputs and persist failures.

    Observation fields: container_id/image_id/configuration/running/healthy/
    graceful_handler/restart_count/exit_code/oom_killed. No secret fields needed.
    """
    signaled: list[str] = []

    def refuse(code: str) -> None:
        raise QuiescenceError(code, signaled)

    def boundary(function, *args):
        try:
            return function(*args)
        except Exception:  # noqa: BLE001 - even callback exception types are untrusted
            raise QuiescenceError("quiescence_boundary_failed", signaled) from None

    expected = deepcopy(expected)
    if (roles not in (WRITERS, WRITERS - {"preview-adjustment-worker"})
            or not isinstance(expected, dict) or set(expected) != roles
            or type(timeout_seconds) is not int or not 0 < timeout_seconds <= 1800):
        refuse("quiescence_scope_invalid")
    for binding in expected.values():
        if (not isinstance(binding, dict)
                or set(binding) != {"container_id", "image_id", "configuration"}
                or any(not isinstance(v, str) for v in binding.values())
                or not re.fullmatch(r"[a-f0-9]{64}", binding["container_id"])
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", binding["image_id"])
                or not re.fullmatch(r"[a-f0-9]{64}", binding["configuration"])):
            refuse("quiescence_binding_invalid")
    if len({x["container_id"] for x in expected.values()}) != len(roles):
        refuse("quiescence_binding_ambiguous")
    baseline: dict = {}
    stopped: set[str] = set()
    last_time = None

    def now() -> float:
        nonlocal last_time
        value = boundary(monotonic)
        if (type(value) not in (int, float) or not math.isfinite(value)
                or (last_time is not None and value < last_time)):
            refuse("quiescence_clock_invalid")
        last_time = value
        return value

    def snapshot(initial=False) -> dict:
        observed = deepcopy(boundary(observe))
        if not isinstance(observed, dict) or set(observed) != roles:
            refuse("quiescence_inventory_changed")
        for role, item in observed.items():
            if (not isinstance(item, dict)
                    or any(item.get(k) != v for k, v in expected[role].items())):
                refuse("quiescence_runtime_changed")
            if any(type(item.get(k)) is not bool for k in
                   ("running", "healthy", "graceful_handler", "oom_killed")):
                refuse("quiescence_observation_invalid")
            restart = item.get("restart_count")
            if type(restart) is not int or restart < 0:
                refuse("quiescence_observation_invalid")
            if initial:
                if not item["running"] or not item["healthy"] or not item["graceful_handler"]:
                    refuse("quiescence_graceful_precondition_missing")
                baseline.setdefault(role, restart)
            if item["oom_killed"] or restart != baseline[role]:
                refuse("quiescence_abnormal_exit")
            if not item["running"]:
                if type(item.get("exit_code")) is not int or item["exit_code"] != 0:
                    refuse("quiescence_abnormal_exit")
                if role not in signaled:
                    refuse("quiescence_unexpected_exit")
            elif role in stopped:
                refuse("quiescence_writer_restarted")
            if role not in signaled and (not item["healthy"] or not item["graceful_handler"]):
                refuse("quiescence_graceful_precondition_missing")
        return observed

    try:
        first = snapshot(initial=True)
        if boundary(verify_models, deepcopy(first)) is not True:
            refuse("quiescence_models_unverified")
        snapshot(initial=True)  # Recheck all preconditions after external validation.
        for phase in (("api",), tuple(sorted(roles - {"api"}))):
            deadline = now() + timeout_seconds
            for role in phase:
                snapshot()
                if now() >= deadline:
                    refuse("quiescence_timeout")
                # A lost signal acknowledgement is uncertain; never send twice.
                signaled.append(role)
                boundary(send_term, expected[role]["container_id"])
            while True:
                current = snapshot()
                if now() >= deadline:
                    refuse("quiescence_timeout")
                if all(not current[role]["running"] for role in phase):
                    stopped.update(phase)
                    break
                if now() >= deadline:
                    refuse("quiescence_timeout")
                boundary(sleep, min(1.0, max(0.0, deadline - now())))
        if roles == WRITERS:
            sessions = boundary(other_client_sessions)
            if type(sessions) is not int or sessions != 0:
                refuse("quiescence_sessions_remain_or_unverified")
        snapshot()
        return {"status": "verified" if roles == WRITERS else "producers_stopped",
                "writers": sorted(stopped),
                "bindings": expected,
                "signaled": signaled,
                **({"other_client_sessions": 0} if roles == WRITERS else {}),
                "migration_authorized": False}
    except QuiescenceError:
        raise
    except (KeyboardInterrupt, SystemExit):
        raise QuiescenceError("quiescence_interrupted", signaled) from None
    except Exception:  # noqa: BLE001 - private callback errors must not leave the boundary
        raise QuiescenceError("quiescence_boundary_failed", signaled) from None
