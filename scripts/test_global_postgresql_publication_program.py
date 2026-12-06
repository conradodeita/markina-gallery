"""Programa puro e staging privado; sem autorização/operação remotas."""
import json
import os
import stat
import sys
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import global_postgresql_publication_executor as publication_module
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
    PublicationProgram,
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
        dsn = "postgresql+psycopg://synthetic:synthetic%24value@db:5432/pyp_fixture"
        item["Config"]["Env"] = ["DATABASE_URL=" + dsn if value.startswith("DATABASE_URL=") else value
                                  for value in item["Config"]["Env"]]
        originals[role]["document"]["services"][role]["environment"]["DATABASE_URL"] = dsn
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


@pytest.mark.parametrize("resolved_lang", [None, "from-operator", "missing"])
def test_worker_engine_unset_is_bare_key_and_compose_must_preserve_null(resolved_lang):
    values = sources()
    receipt, images, _models, snapshots, facials = values
    images["backup-worker"][0]["Config"]["Env"].append("LANG=C.UTF-8")
    # Regenerate candidates from the original snapshots and protected model fixture.
    from scripts.global_postgresql_publication_models import PublicationModels
    documents = values[2].documents
    for role in ("worker", "preview-adjustment-worker"):
        documents[role]["services"][role]["environment"]["LANG"] = None
    models = PublicationModels(documents, values[2].summary)
    executor = PublicationExecutor.__new__(PublicationExecutor)
    executor._program = program((receipt, images, models, snapshots, facials))

    def docker(args, input_text=None):
        if args[:2] == ["image", "inspect"]:
            return json.dumps(images["backup-worker"])
        if args[0] == "compose":
            assert args[1:3] == ["--env-file", "/dev/null"]
            document = bridge._decode_compose_literals(json.loads(input_text))
            env = document["services"]["worker"]["environment"]
            if resolved_lang == "missing":
                env.pop("LANG")
            else:
                env["LANG"] = resolved_lang
            return json.dumps(document)
        assert args[:2] == ["network", "inspect"]
        return json.dumps([{"Id": "1" * 64, "Name": args[2]}])

    executor._maintenance = SimpleNamespace(_docker=docker)
    if resolved_lang is not None:
        with pytest.raises(ValueError):
            executor._service_request("worker")
    else:
        _name, body = executor._service_request("worker")
        assert "LANG" in body["Env"]
        assert not any(value.startswith("LANG=") for value in body["Env"])
        assert bridge.environment_map([value for value in body["Env"] if value != "LANG"])["APP_VERSION"] == receipt.target_sha


@pytest.mark.parametrize("role,key", [("api", "LANG"), ("worker", "DATABASE_URL"), ("web", "PATH")])
def test_program_refuses_other_environment_unsets(role, key):
    values = sources()
    values[2]._documents[role]["services"][role]["environment"][key] = None
    with pytest.raises(PublicationProgramError):
        program(values)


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


@pytest.fixture
def staged_publication(host, monkeypatch, request):
    if sys.platform != "linux" or os.geteuid() != 0:
        pytest.skip("root Linux staging")
    values = sources()
    receipt, images, _models, snapshots, facials = values
    peers = {**snapshots, **facials}
    db = deepcopy(snapshots["worker"]); db["Id"] = "9" * 64
    db["Name"] = "/markina-gallery-db-1"
    db["Config"]["Labels"]["com.docker.compose.service"] = "db"
    db["Config"]["Env"] = ["POSTGRES_DB=pyp_fixture", "POSTGRES_USER=synthetic"]
    db["NetworkSettings"]["Networks"]["markina-gallery_internal"]["Aliases"] = ["db"]
    peers["db"] = db
    retained = {}
    if getattr(request, "param", False):
        from scripts.global_postgresql_host_observation import retained_peer_snapshot
        historical = deepcopy(snapshots["api"])
        historical.update(Id="8" * 64, Name="/preserved-api", RestartCount=2)
        historical["State"].update(Status="exited", Running=False, ExitCode=143)
        peers["historical"] = historical
        retained[historical["Id"]] = retained_peer_snapshot(historical)
    host.plan["peers"] = {item["Id"]: maintenance_module._binding(item) for item in peers.values()}
    maintenance = MaintenanceExecutor(host.plan, authorize=lambda *_: True)
    host.executor = maintenance
    original = host.run
    by_id = {item["Id"]: item for item in peers.values()}
    state = {"schema": PublicationExecutor.schema_start, "oneoffs": {}, "created": [], "events": [],
             "bad_exit": False, "wrong_schema": False, "bad_identity": False}

    def run(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] == maintenance_module.DOCKER:
            if command[:2] == ["container", "ls"]:
                if "--filter" in command:
                    cid = command[-1].removeprefix("id=")
                    return cid if cid in state["oneoffs"] else ""
                return "\n".join([host.item["Id"], *by_id, *state["oneoffs"]])
            if command[0] == "inspect":
                all_items = {host.item["Id"]: host.item, **by_id, **state["oneoffs"]}
                if all(cid in all_items for cid in command[1:]):
                    return json.dumps([all_items[cid] for cid in command[1:]])
            if command[:2] == ["image", "inspect"]:
                for metadata in images.values():
                    if metadata[0]["Id"] == command[2]: return json.dumps(metadata)
            if command[:2] == ["exec", "-i"]:
                assert input_text == publication_module.SCHEMA_SQL
                return json.dumps([state["schema"]])
            if command[0] == "compose" and "config" in command:
                document = bridge._decode_compose_literals(json.loads(input_text))
                if set(document["services"]) <= set(publication_module.TARGETS):
                    return json.dumps(document)
            if command[0] == "start" and command[-1] in state["oneoffs"]:
                item = state["oneoffs"][command[-1]]
                kind = item["Config"]["Labels"][PublicationExecutor.label_prefix + ".kind"]
                current = executor._load()[1]
                assert current["phase"] == kind + "_start_attempted"
                state["events"].append(kind)
                item["State"].update(Status="exited", Running=False, ExitCode=1 if state["bad_exit"] else 0)
                if state["bad_exit"]: raise ValueError("synthetic-private-failure")
                if kind == "migrate":
                    assert current["backup"]["snapshot_id"] == "a" * 64
                    if not state["wrong_schema"]: state["schema"] = PublicationExecutor.schema_final
                    return "schema_revision=" + PublicationExecutor.schema_final + "\n"
                assert json.loads(input_text)["database_url"].startswith("postgresql+psycopg://synthetic:")
                return json.dumps({"snapshot_id": "a" * 64, "archive_size_bytes": 100,
                                   "archive_sha256": "b" * 64, "validated_at": datetime.now(timezone.utc).isoformat()})
            if command[0] == "rm" and command[1] in state["oneoffs"]:
                assert "--force" not in command
                state["oneoffs"].pop(command[1])
                return command[1]
        return original(args, input_text=input_text, timeout=timeout)
    monkeypatch.setattr(maintenance, "_run", run)
    # Only the sealed plan is used by stage; no observer/preflight or model
    # source is bypassed in an operational run by this test of file staging.
    observer_items = {role: item for role, item in peers.items() if role not in {"web", "historical"}} | {"db": db}
    observer = HostObservation({role: {**bridge.adoption_runtime_binding({role: item})[role],
        "project": item["Config"]["Labels"]["com.docker.compose.project"]} for role, item in observer_items.items()},
        {"markina-gallery_internal": "1" * 64}, {}, retained_peers=retained)
    model_sources = {role: {"path": str(host.base / (role + ".json")), "sha256": "c" * 64}
                     for role in observer_items if role != "db"}
    drain = HostDrain(maintenance, observer, model_sources, mode="normal")
    config = host.base / "backup-config"; config.mkdir(mode=0o700)
    monkeypatch.setattr(publication_module, "CONFIG_ROOT", config)
    digests = {}
    for filename in ("repository", "restic-password", "rclone.conf"):
        content = b"synthetic-fixture-only"
        path = config / filename; path.write_bytes(content); path.chmod(0o600)
        import hashlib
        digests[filename] = hashlib.sha256(content).hexdigest()
    compatibility = {"status": "validated", "schema_head": PublicationExecutor.schema_final,
                     "images": {role: item["Image"] for role, item in facials.items()}}
    restore = {"status": "validated", "schema_head": PublicationExecutor.schema_start, "cleanup": "verified"}
    plan = program(values, maintenance_fingerprint=maintenance.fingerprint, drain_fingerprint=drain.fingerprint,
                   backup_config_fingerprint=bridge.digest(digests), compatibility_digest=bridge.digest(compatibility),
                   restore_evidence_digest=bridge.digest(restore))
    host.install()
    executor = PublicationExecutor(plan, maintenance, drain, receipt)
    result = executor.stage(approval=plan.fingerprint)
    def create(name, body):
        kind = body["Labels"][PublicationExecutor.label_prefix + ".kind"]
        assert executor._load()[1]["phase"] == kind + "_create_attempted"
        cid = f"{len(state['created']) + 300:064x}"
        state["created"].append(deepcopy(body))
        env = bridge.environment_map(body["Env"])
        assert "FACIAL_PROCESSING_ENABLED" not in env
        assert "synthetic%24value" not in json.dumps(body["Cmd"])
        item = {"Id": cid, "Name": "/" + name, "Image": body["Image"], "Config": deepcopy(body),
                "HostConfig": deepcopy(body["HostConfig"]), "RestartCount": 0,
                "State": {"Status": "created", "Running": False, "ExitCode": 0, "OOMKilled": False},
                "Mounts": [{"Type": "bind", "Source": str(config), "Destination": "/run/pyp-backup", "RW": False}]
                          if kind == "backup" else []}
        if state["bad_identity"]: item["Image"] = "sha256:" + "f" * 64
        state["oneoffs"][cid] = item
        return cid
    monkeypatch.setattr(executor, "_create", create)
    return SimpleNamespace(executor=executor, plan=plan, host=host, result=result,
                           maintenance=maintenance, drain=drain, state=state, peers=by_id,
                           compatibility=compatibility, restore=restore)


def test_stage_publishes_private_program_once_and_never_changes_services(staged_publication):
    setup = staged_publication
    executor, host, plan, result = setup.executor, setup.host, setup.plan, setup.result
    assert result["phase"] == "prepared" and result["services_modified"] is False
    for path in executor.directory.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600 and path.stat().st_uid == 0
    assert executor._load()[0] == plan.payload
    with pytest.raises(MaintenanceExecutionError): executor.stage(approval=plan.fingerprint)
    assert not any(call[3:4] in (["stop"], ["create"], ["kill"], ["start"]) for call in host.calls)


def test_program_and_drain_cannot_bind_different_originals(staged_publication):
    setup = staged_publication
    # A valid program fingerprint alone cannot reconcile a second inventory.
    setup.plan._payload["facials"]["face-search-worker"]["item"]["Config"]["Env"].append("UNAPPROVED=1")
    with pytest.raises(PublicationProgramError):
        PublicationExecutor(setup.plan, setup.maintenance, setup.drain, setup.executor._receipt)


def data_phase(setup, monkeypatch, **overrides):
    def maintenance(**_):
        setup.state["events"].append("maintenance")
        return {"maintenance_verified": True}
    def drain(**_):
        setup.state["events"].append("drain")
        return {"phase": "quiescence_verified", "result": {"status": "verified", "migration_authorized": False}}
    monkeypatch.setattr(setup.maintenance, "apply", maintenance)
    monkeypatch.setattr(setup.drain, "run", drain)
    monkeypatch.setattr(setup.drain._observer, "database_counts", lambda: {
        "queued_or_processing": 0, "open_transactions": 0, "other_client_sessions": 0})
    args = {"approval": setup.plan.fingerprint, "compatibility_evidence": setup.compatibility,
            "restore_evidence": setup.restore, "authenticate": lambda *_: True}
    return setup.executor.expand_schema(**(args | overrides))


def test_data_phase_orders_existing_components_backup_then_migration(staged_publication, monkeypatch):
    setup = staged_publication
    result = data_phase(setup, monkeypatch)
    assert setup.state["events"] == ["maintenance", "drain", "backup", "migrate"]
    assert result["phase"] == "schema_expanded" and result["schema_revision"] == "20261201_0133"
    assert setup.state["oneoffs"] == {}
    assert result["migration_authorized"] is False
    with pytest.raises(MaintenanceExecutionError): data_phase(setup, monkeypatch)
    assert len(setup.state["events"]) == 4
    assert setup.executor._load()[1]["phase"] == "schema_expanded"


@pytest.mark.parametrize("kind", ["authentication", "evidence_hash", "source_config", "source_name"])
def test_data_preflight_failure_never_enters_maintenance(staged_publication, monkeypatch, kind):
    setup = staged_publication
    overrides = {"authenticate": lambda *_: False} if kind == "authentication" else {}
    if kind == "evidence_hash": setup.compatibility["schema_head"] = "unapproved"
    if kind == "source_config": (publication_module.CONFIG_ROOT / "repository").write_bytes(b"changed")
    if kind == "source_name": setup.peers[setup.plan.payload["sources"]["api"]["item"]["Id"]]["Name"] += "-changed"
    with pytest.raises(MaintenanceExecutionError): data_phase(setup, monkeypatch, **overrides)
    assert setup.state["events"] == [] and setup.executor._load()[1]["phase"] == "prepared"


@pytest.mark.parametrize("kind", ["backup_exit", "identity", "schema"])
def test_data_failure_preserves_oneoff_and_refuses_without_rollback(staged_publication, monkeypatch, kind):
    setup = staged_publication
    setup.state["bad_exit"] = kind == "backup_exit"
    setup.state["bad_identity"] = kind == "identity"
    setup.state["wrong_schema"] = kind == "schema"
    with pytest.raises(MaintenanceExecutionError) as error: data_phase(setup, monkeypatch)
    assert "synthetic-private" not in str(error.value)
    assert setup.executor._load()[1]["phase"] == "refused"
    assert len(setup.state["oneoffs"]) == 1
    assert setup.state["schema"] == "20261113_0126"
    if kind != "schema": assert "migrate" not in setup.state["events"]


@pytest.fixture
def ready_publication(staged_publication, monkeypatch):
    setup = staged_publication
    apply = setup.maintenance.apply
    data_phase(setup, monkeypatch)
    # Exercise the real maintenance executor over its existing Docker/HTTP
    # fixture. Only the already-covered drain boundary is synthesized here.
    apply(approval=setup.maintenance.fingerprint)
    for role in {"api", "worker", "preview-adjustment-worker"} | FACIALS:
        item = setup.peers[setup.plan.payload["sources" if role in publication_module.TARGETS else "facials"][role]["item"]["Id"]]
        item["State"].update(Running=False, Status="exited", ExitCode=0)
    wire_publication_runtime(setup, monkeypatch)
    return setup


def wire_publication_runtime(setup, monkeypatch):
    setup.state.update(service_commands=[], bad_service=None, bad_web_exit=False)
    prior_run = setup.maintenance._run
    prior_create = setup.executor._create

    def run(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] == maintenance_module.DOCKER:
            if command[0] == "rename":
                assert setup.executor._load()[1]["phase"].endswith("_rename_attempted")
                setup.peers[command[1]]["Name"] = "/" + command[2]
                setup.state["service_commands"].append(command)
                return ""
            if command[0] == "stop" and command[-1] in setup.peers:
                assert command[1:3] == ["--timeout", "-1"]
                assert setup.executor._load()[1]["phase"] == "web_stop_attempted"
                setup.peers[command[-1]]["State"].update(Running=False, Status="exited",
                                                        ExitCode=137 if setup.state["bad_web_exit"] else 143)
                setup.state["service_commands"].append(command)
                return ""
            if command[0] == "start" and command[-1] in setup.peers:
                item = setup.peers[command[-1]]
                role = item["Config"]["Labels"]["com.docker.compose.service"]
                phase = setup.executor._load()[1]["phase"]
                assert phase == role + ("_resume_attempted" if role in FACIALS else "_start_attempted")
                item["State"].update(Running=True, Status="running", ExitCode=0, Health={"Status": "healthy"})
                if setup.state["bad_service"] == role: item["State"].update(Running=False, Status="exited", ExitCode=1)
                setup.state["service_commands"].append(command)
                return ""
        return prior_run(args, input_text=input_text, timeout=timeout)
    monkeypatch.setattr(setup.maintenance, "_run", run)

    def create(name, body):
        if "io.pickyourpic.b1.kind" in body["Labels"]:
            return prior_create(name, body)
        role = body["Labels"]["com.docker.compose.service"]
        assert setup.executor._load()[1]["phase"] == role + "_create_attempted"
        cid = f"{400 + len(setup.state['service_commands']):064x}"
        config = {key: deepcopy(value) for key, value in body.items() if key not in {"HostConfig", "NetworkingConfig"}}
        config["Hostname"] = config.get("Hostname") or cid[:12]
        original = setup.plan.payload["sources"][role]["item"]
        networks = deepcopy(original["NetworkSettings"])
        for network, options in body["NetworkingConfig"]["EndpointsConfig"].items():
            networks["Networks"][network].update(options)
        setup.peers[cid] = {"Id": cid, "Name": "/" + name, "Image": body["Image"], "Config": config,
            "HostConfig": deepcopy(body["HostConfig"]), "Mounts": deepcopy(original["Mounts"]),
            "NetworkSettings": networks, "RestartCount": 0,
            "State": {"Running": False, "Status": "created", "Paused": False, "Restarting": False, "OOMKilled": False}}
        setup.state["service_commands"].append(["create", role, cid])
        return cid
    monkeypatch.setattr(setup.executor, "_create", create)


def test_publication_preserves_originals_and_reopens_only_exact_final_inventory(ready_publication, monkeypatch):
    setup = ready_publication
    syntax_checks = []
    original_verify = setup.maintenance._verify

    def verify_with_api_syntax_gate(item, model, hashes, *, check_syntax=True):
        api_record = setup.executor._load()[1].get("services", {}).get("api", {})
        api_phase = api_record.get("phase") if isinstance(api_record, dict) else None
        syntax_checks.append((api_phase, check_syntax))
        return original_verify(item, model, hashes, check_syntax=check_syntax)

    monkeypatch.setattr(setup.maintenance, "_verify", verify_with_api_syntax_gate)
    result = setup.executor.publish_services(approval=setup.plan.fingerprint)
    assert result["phase"] == "services_verified" and setup.host.maintenance is True
    assert any(phase is None and check is False for phase, check in syntax_checks)
    assert any(phase == "created" and check is False for phase, check in syntax_checks)
    assert any(phase == "healthy" and check is True for phase, check in syntax_checks)
    assert all(check is (phase == "healthy") for phase, check in syntax_checks)
    assert list(result["services"]) == sorted(publication_module.TARGETS)  # canonical JSON journal
    creates = [command[1] for command in setup.state["service_commands"] if command[0] == "create"]
    assert creates == ["api", "web", "worker", "preview-adjustment-worker"]
    for source in setup.plan.payload["sources"].values():
        original = setup.peers[source["item"]["Id"]]
        assert original["Name"] == "/" + source["retained_name"] and original["State"]["Running"] is False
        assert original["Config"] == source["item"]["Config"]
    for source in setup.plan.payload["facials"].values():
        item = setup.peers[source["item"]["Id"]]
        assert item["Image"] == source["item"]["Image"] and item["State"]["Running"] is True
    with pytest.raises(MaintenanceExecutionError): setup.maintenance.reverse(approval=setup.maintenance.fingerprint)
    result = setup.executor.reopen(approval=setup.plan.fingerprint)
    assert result["phase"] == "published_verified" and setup.host.maintenance is False
    assert result["peer_digest"] == bridge.digest(result["final_peers"])
    with pytest.raises(MaintenanceExecutionError): setup.executor.publish_services(approval=setup.plan.fingerprint)
    with pytest.raises(MaintenanceExecutionError): setup.executor.reopen(approval=setup.plan.fingerprint)
    assert setup.executor._load()[1]["phase"] == "published_verified"


@pytest.mark.parametrize("kind", ["candidate_exit", "web_abnormal", "extra_peer"])
def test_failed_publication_retains_sources_and_never_reopens(ready_publication, kind):
    setup = ready_publication
    if kind == "candidate_exit": setup.state["bad_service"] = "api"
    if kind == "web_abnormal": setup.state["bad_web_exit"] = True
    if kind == "extra_peer":
        item = deepcopy(next(iter(setup.peers.values())))
        item["Id"] = "8" * 64
        setup.peers[item["Id"]] = item
    with pytest.raises(MaintenanceExecutionError): setup.executor.publish_services(approval=setup.plan.fingerprint)
    assert setup.executor._load()[1]["phase"] == "refused" and setup.host.maintenance is True
    assert all(source["item"]["Id"] in setup.peers for source in setup.plan.payload["sources"].values())
    assert not any(command[0] in {"rm", "restart", "kill"} for command in setup.state["service_commands"])
    if kind == "extra_peer": assert setup.state["service_commands"] == []


def test_reopen_refuses_unrecorded_duplicate_and_preserves_maintenance(ready_publication):
    setup = ready_publication
    setup.executor.publish_services(approval=setup.plan.fingerprint)
    before = setup.host.item["Id"]
    extra = deepcopy(next(iter(setup.peers.values()))); extra["Id"] = "8" * 64
    setup.peers[extra["Id"]] = extra
    with pytest.raises(MaintenanceExecutionError): setup.executor.reopen(approval=setup.plan.fingerprint)
    assert setup.executor._load()[1]["phase"] == "refused"
    assert setup.host.maintenance is True and setup.host.item["Id"] == before


def test_protected_entry_point_keeps_one_lock_for_data_services_and_reopen(staged_publication, monkeypatch):
    setup = staged_publication
    wire_publication_runtime(setup, monkeypatch)
    descriptors = []
    def authorize(*_):
        descriptors.append(setup.maintenance._lock_descriptor)
        return True
    def drain(**_):
        for role in {"api", "worker", "preview-adjustment-worker"} | FACIALS:
            item = setup.peers[setup.plan.payload["sources" if role in publication_module.TARGETS else "facials"][role]["item"]["Id"]]
            item["State"].update(Running=False, Status="exited", ExitCode=0)
        return {"phase": "quiescence_verified", "result": {"status": "verified"}}
    monkeypatch.setattr(setup.maintenance, "_authorize", authorize)
    monkeypatch.setattr(setup.drain, "run", drain)
    monkeypatch.setattr(setup.drain._observer, "database_counts", lambda: {
        "queued_or_processing": 0, "open_transactions": 0, "other_client_sessions": 0})
    result = setup.executor.execute(approval=setup.plan.fingerprint, compatibility_evidence=setup.compatibility,
                                    restore_evidence=setup.restore, authenticate=lambda *_: True)
    assert result["phase"] == "published_verified" and setup.state["events"] == ["backup", "migrate"]
    assert descriptors[0] is None and descriptors[1:] and len(set(descriptors[1:])) == 1
    assert descriptors[1] is not None and setup.maintenance._lock_descriptor is None
    assert setup.host.maintenance is False and setup.state["schema"] == "20261201_0133"


def test_invalid_later_phase_deadline_is_refused_before_data_changes(staged_publication):
    setup = staged_publication
    with pytest.raises(MaintenanceExecutionError):
        setup.executor.execute(approval=setup.plan.fingerprint, compatibility_evidence=setup.compatibility,
                               restore_evidence=setup.restore, authenticate=lambda *_: True, proxy_timeout_seconds=0)
    assert setup.state["events"] == [] and setup.executor._load()[1]["phase"] == "prepared"

@pytest.mark.parametrize('refuse', [False, True])
def test_protected_preflight_keeps_journals_and_runtime_untouched(staged_publication, monkeypatch, refuse):
    setup = staged_publication
    before = {path: path.read_bytes() for path in (setup.executor.directory / 'journal.json',
                                                  setup.maintenance.directory / 'journal.json')}
    # Read-only adapter collaborators have independent model/handler/host contracts.
    # This fixture targets evidence, real files/lock, ordering and the absence of effects.
    reads = []
    monkeypatch.setattr(setup.drain._observer, 'preflight', lambda: reads.append('observer'))
    monkeypatch.setattr(setup.drain, '_model_proof', lambda _: reads.append('models'))
    setup.host.calls.clear()
    kwargs = {'approval': setup.plan.fingerprint, 'compatibility_evidence': setup.compatibility,
              'restore_evidence': setup.restore, 'authenticate': lambda *_: not refuse}
    if refuse:
        with pytest.raises(MaintenanceExecutionError): setup.executor.preflight(**kwargs)
    else:
        result = setup.executor.preflight(**kwargs)
        assert result == {'phase': 'preflight_verified', 'sha': setup.plan.payload['sha'],
                          'fingerprint': setup.plan.fingerprint, 'read_only': True}
        assert reads == ['observer', 'models']
    assert all(path.read_bytes() == content for path, content in before.items())
    assert setup.state['events'] == [] and setup.state['oneoffs'] == {} and setup.state['schema'] == '20261113_0126'
    assert all((call[:3] == maintenance_module.DOCKER and
                call[3] in {'inspect', 'container', 'image', 'network', 'compose', 'exec'})
               or call[0] == '/usr/bin/curl' for call in setup.host.calls)
    assert not any(call[3] == 'compose' and 'up' in call for call in setup.host.calls)


@pytest.mark.parametrize("fault", [None, "historical_evidence", "drain_schema", "drain_sessions"])
def test_expanded_continuity_skips_data_phase_and_keeps_guards(staged_publication, monkeypatch, fault):
    setup = staged_publication
    source = {"sha": "6" * 40, "candidate": "7" * 64, "program": "8" * 64, "run_id": 9, "backup_digest": "a" * 64}
    plan = PublicationProgram(setup.plan.payload | {"schema_start": "20261201_0133", "expansion_source": source})
    executor = PublicationExecutor(plan, setup.maintenance, setup.drain, setup.executor._receipt)
    setup.state["schema"] = PublicationExecutor.schema_final
    backup = {"snapshot_id": "b" * 64}
    monkeypatch.setattr(executor, "_prior_backup", lambda: backup)
    executor.stage(approval=plan.fingerprint)
    events = []

    def apply(**_):
        events.append("maintenance")

    def drain(**_):
        events.append("drain")
        if fault == "drain_schema":
            setup.state["schema"] = "20261113_0126"
        return {"phase": "quiescence_verified", "result": {"status": "verified"}}

    def publish(**_):
        _, journal = executor._load()
        assert journal["phase"] == "schema_expanded" and journal["backup"] == backup
        assert journal["expansion_source"] == source and journal["migration_authorized"] is False
        events.append("publish")

    def reopen(**_):
        events.append("reopen")
        return executor._record("published_verified")

    monkeypatch.setattr(setup.maintenance, "apply", apply)
    monkeypatch.setattr(setup.drain, "run", drain)
    monkeypatch.setattr(setup.drain._observer, "database_counts", lambda: {
        "queued_or_processing": 0, "open_transactions": 0, "other_client_sessions": int(fault == "drain_sessions")})
    monkeypatch.setattr(executor, "publish_services", publish)
    monkeypatch.setattr(executor, "reopen", reopen)
    proofs = []

    def authenticate(kind, evidence, sha):
        assert sha == plan.payload["sha"]
        proofs.append(kind)
        if kind == "expansion":
            return fault != "historical_evidence" and evidence == source
        if kind == "restore":
            return "expansion" in proofs and evidence == setup.restore
        return kind == "compatibility" and evidence == setup.compatibility

    args = {"approval": plan.fingerprint, "compatibility_evidence": setup.compatibility,
            "restore_evidence": setup.restore, "authenticate": authenticate}
    with pytest.raises(MaintenanceExecutionError):
        executor.expand_schema(**args)
    assert events == []
    if fault is None:
        assert executor.execute(**args)["phase"] == "published_verified"
        assert events == ["maintenance", "drain", "publish", "reopen"]
    else:
        with pytest.raises(MaintenanceExecutionError):
            executor.execute(**args)
        assert events == ([] if fault == "historical_evidence" else ["maintenance", "drain"])
    assert proofs == (["compatibility", "expansion"] if fault == "historical_evidence"
                      else ["compatibility", "expansion", "restore"])
    assert setup.state["oneoffs"] == {} and setup.state["created"] == []


def test_preparer_requires_explicit_proof_for_schema_0133():
    source = {"sha": "6" * 40, "candidate": "7" * 64, "program": "8" * 64, "run_id": 9, "backup_digest": "a" * 64}
    normal = program()
    expanded = program(expansion_source=source)
    assert normal.payload["schema_start"] == "20261113_0126" and normal.expansion_source is None
    assert expanded.payload["schema_start"] == "20261201_0133" and expanded.expansion_source == source
    assert expanded.fingerprint != normal.fingerprint
    with pytest.raises(PublicationProgramError):
        program(expansion_source=source | {"program": "../program"})
    unbound = PublicationProgram(normal.payload | {"schema_start": "20261201_0133"})
    with pytest.raises(PublicationProgramError):
        _ = unbound.expansion_source


@pytest.mark.parametrize("role", ["worker", "preview-adjustment-worker"])
@pytest.mark.parametrize("entries,accepted", [(["LANG"], True), ([], True),
    (["LANG", "LANG"], False), (["LANG=C.UTF-8"], False), (["OTHER"], False)])
@pytest.mark.parametrize("state,allow_exited", [("created", False), ("exited", False), ("exited", True)])
def test_candidate_inspection_preserves_explicit_lang_unset(role, entries, accepted, state, allow_exited):
    values = sources()
    receipt, images, models, snapshots, facials = values
    from scripts.global_postgresql_publication_models import PublicationModels
    images["backup-worker"][0]["Config"]["Env"].append("LANG=C.UTF-8")
    documents = models.documents
    for worker in ("worker", "preview-adjustment-worker"):
        documents[worker]["services"][worker]["environment"]["LANG"] = None
    executor = PublicationExecutor.__new__(PublicationExecutor)
    executor._program = program((receipt, images, PublicationModels(documents, models.summary), snapshots, facials))
    source = executor._program.payload["sources"][role]
    model = bridge._decode_compose_literals(source["model"])["services"][role]
    item = deepcopy(source["item"])
    item.update(Id="e" * 64, Name="/" + source["name"], Image=model["image"], RestartCount=0)
    item["Config"]["Hostname"] = item["Id"][:12]
    item["Config"]["Labels"].update(model["labels"])
    item["Config"]["Env"] = [k + "=" + v for k, v in model["environment"].items() if v is not None] + entries
    item["Config"]["StopSignal"] = model["stop_signal"]
    item["State"].update(Status=state, Running=False, Paused=False, Restarting=False, OOMKilled=False)
    before = deepcopy(item)
    executor._inspect = lambda cid: item
    executor._maintenance = SimpleNamespace(_docker=lambda args: json.dumps(images["backup-worker"]))
    if accepted and (state == "created" or allow_exited):
        assert executor._candidate(role, item["Id"], healthy=False, allow_exited=allow_exited) == before
    else:
        with pytest.raises(ValueError): executor._candidate(role, item["Id"], healthy=False, allow_exited=allow_exited)
    assert item == before
