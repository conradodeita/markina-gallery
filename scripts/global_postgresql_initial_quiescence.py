"""Liga coordenadores locais na transição inicial, sem CLI ou sinais reais."""
import math
import re
from copy import deepcopy

from scripts.global_postgresql_backup_runtime import WRITERS
from scripts.global_postgresql_legacy_preview import (
    LEGACY_IMAGE,
    LegacyTransitionError,
    transition_legacy_preview,
)
from scripts.global_postgresql_quiescence import QuiescenceError, _quiesce_roles

LEGACY = "preview-adjustment-worker"
PRODUCERS = WRITERS - {LEGACY}


class InitialQuiescenceError(ValueError):
    def __init__(self, code, phase, signaled, attempted, component_code=None):
        self.receipt = {"status": "refused", "error_code": code, "phase": phase,
                        "signaled": list(signaled), "legacy_signal_attempted": attempted,
                        "migration_authorized": False,
                        **({"component_code": component_code} if component_code is not None else {})}
        super().__init__(code)


def quiesce_initial_legacy_writers(expected, *, observe, verify_models, maintenance_verified,
                                  database_counts, send_term, send_int, timeout_seconds,
                                  monotonic, sleep):
    """Caller authenticates callbacks and persists receipts under the common lock."""
    phase, signaled, attempted = "preflight", [], False
    baseline, previous = {}, None

    def refuse(code):
        raise InitialQuiescenceError(code, phase, signaled, attempted)

    def invoke(callback, *args):
        try:
            return callback(*args)
        except Exception:  # noqa: BLE001 - even exception types from callbacks are untrusted
            raise InitialQuiescenceError("initial_quiescence_boundary_failed", phase, signaled, attempted) from None

    def now():
        nonlocal previous
        value = invoke(monotonic)
        if (type(value) not in (int, float) or not math.isfinite(value)
                or (previous is not None and value < previous)):
            refuse("initial_quiescence_clock_invalid")
        previous = value
        return value

    def read():
        if invoke(maintenance_verified) is not True:
            refuse("initial_quiescence_maintenance_unverified")
        items = deepcopy(invoke(observe))
        if not isinstance(items, dict) or set(items) != WRITERS:
            refuse("initial_quiescence_inventory_changed")
        for role, item in items.items():
            if (not isinstance(item, dict)
                    or any(item.get(key) != value for key, value in expected[role].items())
                    or any(type(item.get(key)) is not bool for key in
                           ("running", "healthy", "graceful_handler", "oom_killed"))
                    or type(item.get("restart_count")) is not int or item["restart_count"] < 0):
                refuse("initial_quiescence_runtime_changed")
            baseline.setdefault(role, item["restart_count"])
            if item["oom_killed"] or item["restart_count"] != baseline[role]:
                refuse("initial_quiescence_restart_or_oom")
            if (role in PRODUCERS and phase in {"legacy", "sessions"}
                    and (item["running"] or type(item.get("exit_code")) is not int or item["exit_code"] != 0)):
                refuse("initial_quiescence_producer_not_stopped")
        legacy = items[LEGACY]
        if legacy["graceful_handler"] is not False:
            refuse("initial_quiescence_legacy_handler_invalid")
        if phase in {"preflight", "producers"} and (not legacy["running"] or not legacy["healthy"]):
            refuse("initial_quiescence_legacy_not_healthy")
        return items

    def counts():
        value = invoke(database_counts)
        if (not isinstance(value, dict)
                or set(value) != {"queued_or_processing", "open_transactions", "other_client_sessions"}
                or any(type(count) is not int or count < 0 for count in value.values())):
            refuse("initial_quiescence_counts_unverified")
        return value

    def term(cid):
        role = next(role for role in PRODUCERS if expected[role]["container_id"] == cid)
        signaled.append(role)
        invoke(send_term, cid)

    def interrupt(cid):
        nonlocal attempted
        attempted = True
        invoke(send_int, cid)

    def producers():
        items = read()
        return {role: items[role] for role in PRODUCERS}

    def models(_items):
        # Approval covers all six models, including the deliberately old worker.
        return invoke(verify_models, read())

    def legacy_observation():
        values = counts()
        items = read()  # revalidate maintenance/producers immediately after SQL
        return {"maintenance": True, "stopped": PRODUCERS, "observed": items[LEGACY],
                "queued_or_processing": values["queued_or_processing"],
                "open_transactions": values["open_transactions"]}

    try:
        expected = deepcopy(expected)
        if (not isinstance(expected, dict) or set(expected) != WRITERS
                or any(not isinstance(value, dict) for value in expected.values())
                or expected[LEGACY].get("image_id") != LEGACY_IMAGE
                or any(set(value) != {"container_id", "image_id", "configuration"}
                       or any(not isinstance(value.get(key), str) or not re.fullmatch(pattern, value[key])
                              for key, pattern in (("container_id", r"[a-f0-9]{64}"),
                                                   ("image_id", r"sha256:[a-f0-9]{64}"),
                                                   ("configuration", r"[a-f0-9]{64}")))
                       for value in expected.values())
                or len({value.get("container_id") for value in expected.values()}) != len(WRITERS)):
            refuse("initial_quiescence_scope_invalid")
        read()
        phase = "producers"
        _quiesce_roles(
            {role: expected[role] for role in PRODUCERS}, roles=PRODUCERS,
            observe=producers, verify_models=models, send_term=term,
            other_client_sessions=None, timeout_seconds=timeout_seconds, monotonic=now, sleep=sleep,
        )
        phase = "legacy"
        transition_legacy_preview(expected=expected[LEGACY], observe=legacy_observation,
                                  send_int=interrupt, monotonic=now, sleep=sleep,
                                  timeout_seconds=timeout_seconds)
        phase = "sessions"
        values = counts()
        items = read()
        if (values["other_client_sessions"] != 0 or values["queued_or_processing"] != 0
                or values["open_transactions"] != 0 or items[LEGACY]["running"]
                or type(items[LEGACY].get("exit_code")) is not int or items[LEGACY]["exit_code"] != 130):
            refuse("initial_quiescence_final_state_unverified")
        return {"status": "verified", "writers": sorted(WRITERS), "bindings": expected,
                "signaled": signaled, "legacy_signal_attempted": attempted,
                "other_client_sessions": 0, "migration_authorized": False}
    except InitialQuiescenceError:
        raise
    except QuiescenceError as error:
        raise InitialQuiescenceError("initial_quiescence_producers_refused", phase,
                                     error.receipt["signaled"], attempted,
                                     error.receipt["error_code"]) from None
    except LegacyTransitionError as error:
        raise InitialQuiescenceError("initial_quiescence_legacy_refused", phase, signaled, attempted,
                                     error.receipt["error_code"]) from None
    except (KeyboardInterrupt, SystemExit):
        raise InitialQuiescenceError("initial_quiescence_interrupted", phase, signaled, attempted) from None
    except Exception:  # noqa: BLE001 - no private model/callback diagnostics escape
        raise InitialQuiescenceError("initial_quiescence_failed", phase, signaled, attempted) from None
