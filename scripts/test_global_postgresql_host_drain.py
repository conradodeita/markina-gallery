"""Integração dos adapters reais com fronteiras Docker/HTTP sintéticas."""
import hashlib
import json
import os
import sys
from copy import deepcopy

import pytest

from scripts import global_postgresql_maintenance_executor as execution
from scripts import global_postgresql_writer_models as writer_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import (
    WRITERS,
    prepare_writer_model_adoption,
)
from scripts.global_postgresql_host_drain import HostDrain
from scripts.global_postgresql_host_observation import (
    HostObservation,
    retained_peer_snapshot,
)
from scripts.global_postgresql_legacy_preview import LEGACY_IMAGE
from scripts.global_postgresql_maintenance_executor import (
    MaintenanceExecutionError,
    MaintenanceExecutor,
)
from scripts.test_global_postgresql_backup_adoption import fixture as writer_fixture
from scripts.test_global_postgresql_maintenance_executor import host as _shared_host

host = _shared_host

pytestmark = pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0, reason="root Linux metadata/flock")


def test_history_requires_maintenance_binding_and_changes_drain_fingerprint(host, monkeypatch):
    drain, _, items, signals, _ = connected(host, monkeypatch)
    old_fingerprint = drain.fingerprint
    historical = deepcopy(items["api"])
    historical.update(Id="8" * 64, Name="/preserved-api")
    historical["State"].update(Running=False, Status="exited")
    snapshot = retained_peer_snapshot(historical)
    drain._observer._retained = {historical["Id"]: snapshot}
    with pytest.raises(ValueError, match="maintenance_evidence_invalid"):
        HostDrain(drain._maintenance, drain._observer, drain._sources, mode="normal")
    drain._maintenance._plan["peers"][historical["Id"]] = snapshot["binding"]
    rebuilt = HostDrain(drain._maintenance, drain._observer, drain._sources, mode="normal")
    assert rebuilt.fingerprint != old_fingerprint
    assert rebuilt.private_context["retained_peers"] == {historical["Id"]: snapshot}
    assert signals == []


def connected(host, monkeypatch, *, legacy=False):
    items, images, sources = {}, {}, {}
    root = host.base / "writer-models"; root.mkdir(mode=0o700)
    monkeypatch.setattr(writer_files, "MODEL_ROOT", root)
    for index, role in enumerate(sorted(WRITERS), 1):
        item, image, _ = writer_fixture(role)
        item.update(Id=f"{index + 100:064x}", Image="sha256:" + f"{index + 50:064x}", RestartCount=0)
        if legacy and role == "preview-adjustment-worker": item["Image"] = LEGACY_IMAGE
        image["Id"] = item["Image"]
        item["State"].update(Status="running", Paused=False, Restarting=False, OOMKilled=False, ExitCode=0)
        item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = "1" * 64
        context = {"expected_container_id": item["Id"], "expected_image_id": item["Image"],
                   "expected_project": "markina-gallery",
                   "expected_runtime_sha256": execution._binding(item)["configuration"]}
        document = prepare_writer_model_adoption(role, item, image, **context).private_document
        payload = json.dumps(bridge._escape_compose(document)).encode()
        path = root / (role + ".json"); path.write_bytes(payload); path.chmod(0o600)
        sources[role] = {"path": str(path), "sha256": hashlib.sha256(payload).hexdigest()}
        items[role], images[image["Id"]] = item, image
    db = deepcopy(items["worker"])
    db["Id"] = "d" * 64; db["Config"]["Labels"]["com.docker.compose.service"] = "db"
    items["db"] = db
    host.peer["Config"]["Labels"]["com.docker.compose.service"] = "web"
    host.plan["peers"] = {item["Id"]: execution._binding(item) for item in [host.peer, *items.values()]}
    executor = MaintenanceExecutor(host.plan, authorize=lambda *_: host.authorized)
    host.executor = executor
    observer_plan = {role: {**execution._binding(item), "project": "markina-gallery"} for role, item in items.items()}
    observer = HostObservation(observer_plan, {"markina-gallery_internal": "1" * 64},
                               {role: "c" * 64 for role in WRITERS if not legacy or role != "preview-adjustment-worker"})
    signals = []
    counts = {"visibility": True, "queued_or_processing": 0, "open_transactions": 0, "other_client_sessions": 0}
    original = host.run

    def run(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] == execution.DOCKER:
            if command[:2] == ["container", "ls"] and "--filter" not in command:
                return "\n".join(item["Id"] for item in [host.item, host.peer, *items.values()])
            if command[0] == "inspect" and command[1:] != ["f" * 64]:
                return json.dumps([host.item, host.peer, *items.values()])
            if command[:2] == ["image", "inspect"] and command[2] in images:
                return json.dumps([images[command[2]]])
            if command[0] == "compose" and command[-3:] == ["config", "--format", "json"]:
                return json.dumps(bridge._decode_compose_literals(json.loads(input_text)))
            if command[0] == "exec" and "python" in command:
                return json.dumps({"sha256": "c" * 64})
            if command[:2] == ["exec", "-i"]:
                return json.dumps(counts)
            if command[:2] == ["kill", "--signal"]:
                import fcntl
                descriptor = os.open(execution.LOCK, os.O_RDWR)
                try:
                    with pytest.raises(BlockingIOError):
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(descriptor)
                role = next(role for role, item in items.items() if item["Id"] == command[3])
                journal = json.loads(drain._journal.read_text())
                assert journal["phase"] == "signal_attempted"
                assert journal["attempts"][-1] == {"role": role, "container_id": command[3], "signal": command[2]}
                if role != "api": assert not items["api"]["State"]["Running"]
                if command[2] == "SIGINT": assert all(not items[other]["State"]["Running"] for other in WRITERS - {role})
                signals.append((role, command[2]))
                items[role]["State"].update(Running=False, Status="exited", ExitCode=130 if command[2] == "SIGINT" else 0)
                items[role]["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = ""
                return command[3]
        return original(args, input_text=input_text, timeout=timeout)
    monkeypatch.setattr(executor, "_run", run)
    monkeypatch.setattr(observer, "_docker", lambda args, **kw: run([*execution.DOCKER, *args], **kw))
    drain = HostDrain(executor, observer, sources, mode="initial-legacy" if legacy else "normal")
    host.install()
    executor.apply(approval=executor.fingerprint)
    return drain, observer, items, signals, counts


@pytest.mark.parametrize("legacy", [False, True])
def test_actual_adapters_and_coordinators_drain_exact_writers_under_maintenance(host, monkeypatch, legacy):
    drain, _, items, signals, _ = connected(host, monkeypatch, legacy=legacy)
    result = drain.run(approval=drain.fingerprint)
    assert result["phase"] == "quiescence_verified" and result["migration_authorized"] is False
    assert result["result"]["status"] == "verified" and len(signals) == 6
    assert signals[0] == ("api", "SIGTERM")
    if legacy: assert signals[-1] == ("preview-adjustment-worker", "SIGINT")
    else: assert all(signal == "SIGTERM" for _, signal in signals)
    assert all(not items[role]["State"]["Running"] for role in WRITERS)
    assert host.record()["phase"] == "maintenance_verified"
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert len(signals) == 6
    # The peer exception is restricted to observation during this exact drain;
    # it cannot be reused to reopen traffic on an unapproved runtime.
    with pytest.raises(MaintenanceExecutionError):
        host.executor.reverse(approval=host.executor.fingerprint)


def test_model_tamper_prevents_every_signal(host, monkeypatch):
    drain, _, _, signals, _ = connected(host, monkeypatch, legacy=True)
    path = drain._sources["worker"]["path"]
    with open(path, "wb") as stream: stream.write(b"synthetic-private-changed")
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert signals == []
    assert json.loads(drain._journal.read_text())["phase"] == "refused"


def test_maintenance_loss_prevents_signal_and_does_not_reopen_proxy(host, monkeypatch):
    drain, _, _, signals, _ = connected(host, monkeypatch)
    host.http_bad = True
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert signals == [] and host.counter == 1


def test_other_client_session_refuses_after_drain_without_migration(host, monkeypatch):
    drain, _, _, signals, counts = connected(host, monkeypatch)
    counts["other_client_sessions"] = 1
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    journal = json.loads(drain._journal.read_text())
    assert len(signals) == 6 and journal["phase"] == "refused"
    assert journal["migration_authorized"] is False


def test_unrelated_peer_change_is_never_covered_by_writer_lifecycle_exception(host, monkeypatch):
    drain, _, _, signals, _ = connected(host, monkeypatch)
    host.peer["Config"]["Env"].append("CHANGED=synthetic")
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert signals == []


def test_combined_fingerprint_requires_its_own_authorization(host, monkeypatch):
    drain, _, _, signals, _ = connected(host, monkeypatch)
    seen = []

    def authorize(operation, sha, fingerprint):
        seen.append((operation, sha, fingerprint))
        return fingerprint == host.executor.fingerprint
    monkeypatch.setattr(host.executor, "_authorize", authorize)
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert seen == [("quiesce", host.plan["sha"], drain.fingerprint)]
    assert signals == []


def test_failed_attempt_persistence_prevents_the_first_signal(host, monkeypatch):
    drain, _, _, signals, _ = connected(host, monkeypatch)
    original = bridge._write_private_file

    def write(path, payload):
        if path.name.startswith(".writers-journal-"):
            raise OSError("synthetic-private-error")
        return original(path, payload)
    monkeypatch.setattr(bridge, "_write_private_file", write)
    with pytest.raises(MaintenanceExecutionError) as error:
        drain.run(approval=drain.fingerprint)
    assert signals == [] and "synthetic-private" not in str(error.value)
    assert json.loads(drain._journal.read_text())["phase"] == "preflight"


def test_observer_plan_cannot_change_after_approval_fingerprint_was_prepared(host, monkeypatch):
    drain, observer, _, signals, _ = connected(host, monkeypatch)
    observer._handlers["worker"] = "f" * 64
    with pytest.raises(MaintenanceExecutionError): drain.run(approval=drain.fingerprint)
    assert signals == [] and not drain._journal.exists()



def test_drain_handles_normal_exit_between_inspect_and_handler_probe(host, monkeypatch):
    drain, observer, items, signals, _ = connected(host, monkeypatch, legacy=True)
    role = "face-maintenance-worker"
    item = items[role]
    execute = drain._maintenance._run
    observe = observer._docker
    interrupted_probes = []

    def run(args, **kwargs):
        result = execute(args, **kwargs)
        if args[3:] == ["kill", "--signal", "SIGTERM", item["Id"]]:
            item["State"].update(Status="running", Running=True)
            item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = "1" * 64
        return result

    def docker(args, **kwargs):
        if (args[0] == "exec" and item["Id"] in args and "python" in args
                and (role, "SIGTERM") in signals and not interrupted_probes):
            item["State"].update(Status="exited", Running=False, ExitCode=0)
            item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = ""
            interrupted_probes.append(role)
            raise bridge.BridgeError("protected_command_failed")
        return observe(args, **kwargs)

    monkeypatch.setattr(drain._maintenance, "_run", run)
    monkeypatch.setattr(observer, "_docker", docker)
    result = drain.run(approval=drain.fingerprint)
    assert result["phase"] == "quiescence_verified"
    assert interrupted_probes == [role] and signals.count((role, "SIGTERM")) == 1
    assert signals[-1] == ("preview-adjustment-worker", "SIGINT")
