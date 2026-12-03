"""Programa puro e staging privado; sem autorização/operação remotas."""
import json
import os
import stat
import sys
from copy import deepcopy

import pytest

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_drain import HostDrain
from scripts.global_postgresql_host_observation import HostObservation
from scripts.global_postgresql_maintenance_executor import (
    MaintenanceExecutionError,
    MaintenanceExecutor,
)
from scripts.global_postgresql_publication_executor import PublicationExecutor
from scripts.global_postgresql_publication_models import prepare_publication_models
from scripts.global_postgresql_publication_program import (
    FACIALS,
    PublicationProgramError,
    prepare_publication_program,
)
from scripts.test_global_postgresql_backup_runtime import writer_fixture
from scripts.test_global_postgresql_maintenance_executor import host as _shared_host
from scripts.test_global_postgresql_publication_models import fixture

host = _shared_host


def sources():
    receipt, images, originals, expected = fixture()
    models = prepare_publication_models(receipt, images, originals, expected)
    snapshots = {role: deepcopy(pair["item"]) for role, pair in originals.items()}
    facials = {}
    for index, role in enumerate(sorted(FACIALS), 1):
        _, item, _ = writer_fixture(role)
        item["Id"] = f"{index + 200:064x}"
        item["Config"]["Hostname"] = item["Id"][:12]
        facials[role] = item
    for role, item in [*snapshots.items(), *facials.items()]:
        item.update(Name="/markina-gallery-" + role + "-1", RestartCount=0)
        item["State"].update(Running=True, Status="running", Paused=False, Restarting=False, OOMKilled=False)
        item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = "1" * 64
    # NetworkIDs enter the binding. Recreate the proof from the completed
    # synthetic snapshot, never mutate a verified binding to make it match.
    for role, item in snapshots.items():
        originals[role]["item"] = item
        expected[role] = {**bridge.adoption_runtime_binding({role: item})[role], "project": expected[role]["project"]}
    models = prepare_publication_models(receipt, images, originals, expected)
    return receipt, images, models, snapshots, facials


def program(values=None, **overrides):
    receipt, images, models, snapshots, facials = values or sources()
    args = {"maintenance_fingerprint": "a" * 64, "drain_fingerprint": "b" * 64,
            "originals": snapshots, "facial_originals": facials,
            "compatibility_digest": "c" * 64, "restore_evidence_digest": "d" * 64,
            "backup_config_fingerprint": "e" * 64}
    return prepare_publication_program(receipt, images, models, **(args | overrides))


def test_program_retains_exact_originals_and_does_not_declare_approval():
    values = sources(); before = deepcopy(values)
    result = program(values)
    assert result.summary["deployment_authorized"] is result.summary["migration_authorized"] is False
    assert result.summary["retained_originals"] is True
    for role, source in result.payload["sources"].items():
        assert source["item"] == values[3][role]
        assert source["retained_name"] == "pyp-b1-retained-" + role + "-" + values[3][role]["Id"][:12]
    assert values == before
    assert "synthetic-private" not in repr(result) + json.dumps(result.summary)


@pytest.mark.parametrize("kind", ["backup_enabled", "wrong_binding", "missing_facial", "evidence_missing"])
def test_program_refuses_incomplete_or_enabled_context(kind):
    values = sources()
    if kind == "backup_enabled":
        # Program checks candidate Env independently of a provenance assertion.
        values[2]._documents["worker"]["services"]["worker"]["environment"]["GLOBAL_POSTGRESQL_BACKUP_ENABLED"] = "true"
    if kind == "wrong_binding": values[3]["api"]["Id"] = "f" * 64
    if kind == "missing_facial": values[4].pop("face-index-worker")
    with pytest.raises(PublicationProgramError):
        program(values, **({"restore_evidence_digest": ""} if kind == "evidence_missing" else {}))


@pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0, reason="root Linux staging")
def test_stage_publishes_private_program_once_and_never_changes_services(host, monkeypatch):
    values = sources()
    receipt, images, _models, snapshots, facials = values
    peers = {**snapshots, **facials}
    host.plan["peers"] = {item["Id"]: maintenance_module._binding(item) for item in peers.values()}
    maintenance = MaintenanceExecutor(host.plan, authorize=lambda *_: True)
    host.executor = maintenance
    original = host.run
    by_id = {item["Id"]: item for item in peers.values()}

    def run(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] == maintenance_module.DOCKER:
            if command[:2] == ["container", "ls"]:
                return "\n".join([host.item["Id"], *by_id])
            if command[0] == "inspect":
                all_items = {host.item["Id"]: host.item, **by_id}
                return json.dumps([all_items[cid] for cid in command[1:]])
            if command[:2] == ["image", "inspect"]:
                for metadata in images.values():
                    if metadata[0]["Id"] == command[2]: return json.dumps(metadata)
        return original(args, input_text=input_text, timeout=timeout)
    monkeypatch.setattr(maintenance, "_run", run)
    # Only the sealed plan is used by stage; no observer/preflight or model
    # source is bypassed in an operational run by this test of file staging.
    db = deepcopy(snapshots["worker"]); db["Id"] = "9" * 64
    db["Config"]["Labels"]["com.docker.compose.service"] = "db"
    observer_items = {role: item for role, item in peers.items() if role != "web"} | {"db": db}
    observer = HostObservation({role: {**bridge.adoption_runtime_binding({role: item})[role],
        "project": item["Config"]["Labels"]["com.docker.compose.project"]} for role, item in observer_items.items()},
        {"markina-gallery_internal": "1" * 64}, {})
    model_sources = {role: {"path": str(host.base / (role + ".json")), "sha256": "c" * 64}
                     for role in observer_items if role != "db"}
    drain = HostDrain(maintenance, observer, model_sources, mode="normal")
    plan = program(values, maintenance_fingerprint=maintenance.fingerprint, drain_fingerprint=drain.fingerprint)
    host.install()
    executor = PublicationExecutor(plan, maintenance, drain, receipt)
    result = executor.stage(approval=plan.fingerprint)
    assert result["phase"] == "prepared" and result["services_modified"] is False
    for path in executor.directory.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600 and path.stat().st_uid == 0
    assert executor._load()[0] == plan.payload
    with pytest.raises(MaintenanceExecutionError): executor.stage(approval=plan.fingerprint)
    assert not any(call[3:4] in (["stop"], ["create"], ["kill"], ["start"]) for call in host.calls)
