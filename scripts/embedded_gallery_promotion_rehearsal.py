"""Ensaio offline da promoção 0139, sem adaptador para produção."""

from dataclasses import dataclass

PREVIOUS = "20261213_0138"
TARGET = "20261230_0139"
SERVICES = ("api", "worker", "web", "proxy")


class RehearsalRefused(RuntimeError):
    """A simulação recusou uma ação que não tinha evidência."""


@dataclass(frozen=True)
class Evidence:
    fingerprint: str
    previous_runtime_on_target: bool


def rehearse(adapter, evidence, record):
    """Executa a sequência contra a fixture, registrando fases sem dados do host."""
    if adapter.inventory_fingerprint() != evidence.fingerprint or adapter.schema() != PREVIOUS:
        raise RehearsalRefused("baseline_changed")
    adapter.verify_package_and_recovery()
    adapter.stage_without_traffic()
    record("staged")

    try:
        adapter.isolate_traffic()
        record("traffic_isolated")
        adapter.drain_writers()
        if not adapter.writers_stopped() or adapter.schema() != PREVIOUS:
            raise RehearsalRefused("migration_preconditions_changed")
        record("migration_started")
        adapter.expand_schema(PREVIOUS, TARGET)
        if adapter.schema() != TARGET:
            raise RehearsalRefused("migration_revision_unverified")
        adapter.verify_schema_expansion()
        record("schema_expanded")
        for service in SERVICES:
            adapter.promote(service)
            record(f"promoted:{service}")
        adapter.verify_candidate()
        adapter.open_traffic()
        record("candidate_verified")
        return "candidate_verified"
    except RuntimeError:
        record("promotion_failed")

    try:
        if not adapter.traffic_isolated():
            raise RehearsalRefused("traffic_not_isolated")
        # O estado é relido mesmo quando a chamada de expansão falha.
        observed = adapter.schema()
        if observed not in (PREVIOUS, TARGET):
            raise RehearsalRefused("schema_unknown")
        if observed == TARGET:
            adapter.verify_schema_expansion()
            if not evidence.previous_runtime_on_target:
                raise RehearsalRefused("previous_runtime_compatibility_missing")
        adapter.restore_previous_runtime(observed)
        adapter.verify_previous_runtime(observed)
        adapter.open_traffic()
        record("restored_previous_runtime")
        return "restored_previous_runtime"
    except RuntimeError:
        record("recovery_required")
        return "recovery_required"
