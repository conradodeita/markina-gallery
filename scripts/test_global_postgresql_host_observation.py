import json
from copy import deepcopy

import pytest

from scripts import global_postgresql_host_observation as host
from scripts import production_app_compose_bridge as bridge


def fixture():
    items, plan = {}, {}
    for index, role in enumerate(sorted(host.ROLES), 1):
        item = {"Id": f"{index:064x}", "Image": "sha256:" + "a" * 64,
                "Config": {"Labels": {"com.docker.compose.project": "markina-gallery",
                                      "com.docker.compose.service": role},
                           "Env": ["PRIVATE=synthetic-secret"]},
                "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}}, "Mounts": [],
                "NetworkSettings": {"Networks": {"internal": {"Aliases": [role],
                                                              "NetworkID": "f" * 64,
                                                              "IPAddress": "172.20.0.5"}}},
                "State": {"Running": True, "Status": "running", "Paused": False,
                          "Restarting": False, "Health": {"Status": "healthy"},
                          "OOMKilled": False, "ExitCode": 0}, "RestartCount": 0}
        items[role] = item
        plan[role] = {"container_id": item["Id"], "image_id": item["Image"],
                      "project": "markina-gallery",
                      "configuration": bridge.adoption_runtime_binding({role: item})[role]["configuration"]}
    observer = host.HostObservation(plan, {"internal": "f" * 64},
                                    {role: "c" * 64 for role in host.WRITERS})
    calls = []
    counts = {"visibility": True, "queued_or_processing": 0,
              "open_transactions": 0, "other_client_sessions": 0}

    def docker(args, **kwargs):
        calls.append((args, kwargs))
        if args[:2] == ["container", "ls"]:
            assert "--no-trunc" in args
            return "\n".join(item["Id"] for item in items.values())
        if args[0] == "inspect":
            return json.dumps(list(items.values()))
        if args[:2] == ["network", "inspect"]:
            return json.dumps([{"Name": "internal", "Id": "f" * 64}])
        if args[0] == "exec" and "python" in args:
            assert args[-1] in host.HANDLER_FILES.values()
            return json.dumps({"sha256": "c" * 64})
        if args[:2] == ["exec", "-i"]:
            assert args[-1] == host.PSQL_SCRIPT and kwargs["input_text"] == host.COUNTS_SQL
            return json.dumps(counts)
        pytest.fail("unexpected command")

    observer._docker = docker
    return observer, items, calls, counts


def test_fresh_preflight_and_counts_never_expose_private_values():
    observer, _, calls, _ = fixture()
    result = observer.preflight()
    assert set(result) == host.WRITERS
    assert all(item["graceful_handler"] for item in result.values())
    assert "synthetic-secret" not in json.dumps(result) + repr(observer)
    assert observer.database_counts() == {"queued_or_processing": 0, "open_transactions": 0,
                                         "other_client_sessions": 0}
    assert all(args[0] in {"container", "inspect", "network", "exec"} for args, _ in calls)


def historical_fixture(*, approve=True):
    observer, items, calls, counts = fixture()
    old = deepcopy(items["api"])
    old.update(Id="e" * 64, Name="/preserved-api", RestartCount=2)
    old["State"].update(Running=False, Status="exited", ExitCode=143)
    items["historical"] = old
    if approve:
        observer._retained = {old["Id"]: host.retained_peer_snapshot(old)}
    return observer, items, calls, counts


def test_explicit_stopped_history_is_checked_without_mutating_or_selecting_it():
    observer, items, calls, _ = historical_fixture()
    snapshot = deepcopy(items["historical"])
    assert set(observer.preflight()) == host.WRITERS
    assert set(observer.observe()) == host.WRITERS
    assert items["historical"] == snapshot
    assert all(args[0] in {"container", "inspect", "network", "exec"} for args, _ in calls)


@pytest.mark.parametrize("change", ["unapproved", "running", "missing", "config", "identity", "name", "restart", "exit"])
def test_historical_drift_or_unapproved_duplicate_is_refused(change):
    observer, items, _, _ = historical_fixture(approve=change != "unapproved")
    if change != "unapproved":
        observer.preflight()
    old = items["historical"]
    if change == "running": old["State"].update(Running=True, Status="running")
    if change == "missing": del items["historical"]
    if change == "config": old["Config"]["Env"].append("CHANGED=synthetic-secret")
    if change == "identity": old["Id"] = "f" * 64
    if change == "name": old["Name"] = "/unreviewed-name"
    if change == "restart": old["RestartCount"] += 1
    if change == "exit": old["State"]["ExitCode"] = 0
    with pytest.raises(host.ObservationError):
        observer.preflight() if change == "unapproved" else observer.observe()


@pytest.mark.parametrize("role,project", [("db", "markina-gallery"), ("api", "clearbudget"),
                                          ("unreviewed-worker", "markina-gallery")])
def test_history_cannot_exclude_database_or_third_party(role, project):
    _, items, _, _ = historical_fixture()
    old = items["historical"]
    old["Config"]["Labels"].update({"com.docker.compose.service": role, "com.docker.compose.project": project})
    with pytest.raises(host.ObservationError): host.retained_peer_snapshot(old)


@pytest.mark.parametrize("role", ["face-gemma-index-worker", "raw-development-worker"])
def test_known_dormant_roles_require_exact_stopped_inventory_and_never_become_writers(role):
    observer, items, _, _ = historical_fixture(approve=False)
    old = items["historical"]
    old["Config"]["Labels"]["com.docker.compose.service"] = role
    with pytest.raises(host.ObservationError): observer.preflight()
    observer._retained = {old["Id"]: host.retained_peer_snapshot(old)}
    assert set(observer.preflight()) == host.WRITERS
    old["State"].update(Running=True, Status="running")
    with pytest.raises(host.ObservationError): observer.observe()


def test_operational_id_cannot_be_registered_as_history():
    observer, items, _, _ = historical_fixture()
    snapshot = next(iter(observer._retained.values()))
    cid = items["api"]["Id"]
    snapshot["binding"]["container_id"] = cid
    with pytest.raises(host.ObservationError):
        host.HostObservation(observer._plan, observer._networks, observer._handlers, retained_peers={cid: snapshot})


def test_stop_releases_endpoint_without_invalidating_declarative_config():
    observer, items, _, _ = fixture()
    before = observer.preflight()
    item = items["worker"]
    item["State"].update(Running=False, Status="exited")
    item["NetworkSettings"]["Networks"]["internal"].update(IPAddress="", EndpointID="")
    after = observer.observe()
    assert not after["worker"]["running"]
    assert before["worker"]["configuration"] == after["worker"]["configuration"]


@pytest.mark.parametrize("field", ["Config", "HostConfig", "Mounts"])
def test_configuration_drift_is_refused(field):
    observer, items, _, _ = fixture()
    observer.preflight()
    if field == "Mounts":
        items["worker"][field].append({"Source": "synthetic"})
    else:
        items["worker"][field]["Changed"] = "synthetic-secret"
    with pytest.raises(host.ObservationError, match="^b1_observation_failed$"):
        observer.observe()


def test_network_alias_change_is_not_treated_as_dynamic():
    observer, items, _, _ = fixture()
    observer.preflight()
    items["api"]["NetworkSettings"]["Networks"]["internal"]["Aliases"] = ["unexpected"]
    with pytest.raises(host.ObservationError):
        observer.observe()


@pytest.mark.parametrize("change", ["extra", "missing", "identity", "restart", "network_field"])
def test_inventory_or_state_changes_block_observation(change):
    observer, items, _, _ = fixture()
    observer.preflight()
    if change == "extra":
        items["extra"] = deepcopy(items["worker"])
        items["extra"]["Id"] = "e" * 64
        items["extra"]["Config"]["Labels"]["com.docker.compose.service"] = "unknown-worker"
    elif change == "missing":
        del items["api"]
    elif change == "identity":
        items["api"]["Id"] = "e" * 64
    elif change == "network_field":
        items["api"]["NetworkSettings"]["Networks"]["internal"]["Unknown"] = "synthetic"
    else:
        items["api"]["RestartCount"] += 1
    with pytest.raises(host.ObservationError):
        observer.observe()


@pytest.mark.parametrize("field,value", [("visibility", False), ("other_client_sessions", True),
                                          ("open_transactions", -1), ("queued_or_processing", "0")])
def test_insufficient_visibility_or_invalid_counts_do_not_become_zero(field, value):
    observer, _, _, counts = fixture()
    observer.preflight()
    counts[field] = value
    with pytest.raises(host.ObservationError, match="b1_database_observation_failed"):
        observer.database_counts()


def test_idle_client_sessions_are_preserved_and_fixed_query_is_readonly():
    observer, _, _, counts = fixture()
    observer.preflight()
    counts["other_client_sessions"] = 2
    assert observer.database_counts()["other_client_sessions"] == 2
    assert "BEGIN READ ONLY" in host.COUNTS_SQL and "statement_timeout='5s'" in host.COUNTS_SQL
    assert "backend_type='client backend'" in host.COUNTS_SQL
    assert "pg_read_all_stats" in host.COUNTS_SQL
    assert "state IN" not in host.COUNTS_SQL


def test_db_health_changed_during_query_is_refused():
    observer, items, _, _ = fixture()
    observer.preflight()
    original = observer._docker

    def docker(args, **kwargs):
        result = original(args, **kwargs)
        if args[:2] == ["exec", "-i"]:
            items["db"]["State"]["Health"]["Status"] = "unhealthy"
        return result

    observer._docker = docker
    with pytest.raises(host.ObservationError):
        observer.database_counts()


def test_raw_command_errors_are_sanitized():
    observer, _, _, _ = fixture()

    def fail(*_args, **_kwargs):
        raise RuntimeError("synthetic-secret")

    observer._docker = fail
    with pytest.raises(host.ObservationError) as error:
        observer.preflight()
    assert str(error.value) == "b1_observation_preflight_failed"


def test_local_socket_is_explicit_and_no_shell(monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "_run", lambda args, **kwargs: calls.append((args, kwargs)) or "[]")
    host.HostObservation._docker(["inspect", "a" * 64])
    assert calls[0][0][:3] == ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock"]


def test_legacy_image_never_gets_graceful_attestation_from_hash():
    observer, items, _, _ = fixture()
    items["preview-adjustment-worker"]["Image"] = host.LEGACY_IMAGE
    observer._plan["preview-adjustment-worker"]["image_id"] = host.LEGACY_IMAGE
    observer._plan["preview-adjustment-worker"]["configuration"] = bridge.adoption_runtime_binding(
        {"preview-adjustment-worker": items["preview-adjustment-worker"]}
    )["preview-adjustment-worker"]["configuration"]
    assert observer.preflight()["preview-adjustment-worker"]["graceful_handler"] is False


def test_normal_coordinator_consumes_actual_adapter_observations():
    from scripts.global_postgresql_quiescence import quiesce_writers

    observer, items, _, _ = fixture()
    first = observer.preflight()
    expected = {role: {key: item[key] for key in ("container_id", "image_id", "configuration")}
                for role, item in first.items()}
    signaled = []

    def signal(cid):
        role = next(role for role, item in items.items() if item["Id"] == cid)
        if role != "api":
            assert not items["api"]["State"]["Running"]
        signaled.append(role)
        items[role]["State"].update(Running=False, Status="exited")
        items[role]["NetworkSettings"]["Networks"]["internal"]["IPAddress"] = ""

    result = quiesce_writers(
        expected, observe=observer.observe, verify_models=lambda _: True,
        send_term=signal, other_client_sessions=lambda: observer.database_counts()["other_client_sessions"],
        timeout_seconds=5, monotonic=lambda: 0.0, sleep=lambda _: None,
    )
    assert result["status"] == "verified" and len(signaled) == 6
    assert result["migration_authorized"] is False
    # Signals/model approval are synthetic boundaries; no Docker command mutates.


def test_network_identity_recreation_is_not_ignored():
    observer, _, _, _ = fixture()
    observer.preflight()
    original = observer._docker

    def docker(args, **kwargs):
        if args[:2] == ["network", "inspect"]:
            return json.dumps([{"Name": "internal", "Id": "d" * 64}])
        return original(args, **kwargs)

    observer._docker = docker
    with pytest.raises(host.ObservationError):
        observer.observe()


def test_handler_source_hash_mismatch_is_refused():
    observer, _, _, _ = fixture()
    original = observer._docker

    def docker(args, **kwargs):
        if args[0] == "exec" and "python" in args:
            return json.dumps({"sha256": "e" * 64})
        return original(args, **kwargs)

    observer._docker = docker
    with pytest.raises(host.ObservationError, match="preflight_failed"):
        observer.preflight()


def test_full_preflight_binding_cannot_be_replaced_by_lifecycle_projection():
    observer, items, _, _ = fixture()
    items["worker"]["NetworkSettings"]["Networks"]["internal"]["IPAddress"] = "172.20.0.9"
    with pytest.raises(host.ObservationError, match="preflight_failed"):
        observer.preflight()


def test_methods_require_preflight_and_cannot_leak_raw_plan():
    observer, _, _, _ = fixture()
    with pytest.raises(host.ObservationError, match="^b1_observation_failed$"):
        observer.observe()
    with pytest.raises(host.ObservationError, match="^b1_database_observation_failed$"):
        observer.database_counts()
    assert "synthetic-secret" not in repr(observer)


def test_endpoint_cannot_claim_approved_name_with_different_network_id():
    observer, items, _, _ = fixture()
    observer.preflight()
    items["worker"]["NetworkSettings"]["Networks"]["internal"]["NetworkID"] = "d" * 64
    with pytest.raises(host.ObservationError):
        observer.observe()


@pytest.mark.parametrize("fault", [None, "unsignaled", "running", "exit", "restart", "config", "hash", "output_limit"])
def test_handler_probe_race_requires_signaled_writer_and_verified_normal_exit(fault):
    observer, items, calls, _ = fixture()
    initial = observer.preflight()
    role = "face-maintenance-worker"
    item = items[role]
    docker = observer._docker
    failed = []

    def race(args, **kwargs):
        if args[0] != "exec" or item["Id"] not in args or "python" not in args:
            return docker(args, **kwargs)
        failed.append(role)
        if fault == "hash":
            return json.dumps({"sha256": "e" * 64})
        if fault != "running":
            item["State"].update(Running=False, Status="exited", ExitCode=137 if fault == "exit" else 0)
            item["NetworkSettings"]["Networks"]["internal"]["NetworkID"] = ""
        if fault == "restart": item["RestartCount"] += 1
        if fault == "config": item["Config"]["Env"].append("CHANGED=1")
        raise bridge.BridgeError("protected_command_output_too_large" if fault == "output_limit" else "protected_command_failed")

    observer._docker = race
    calls.clear()
    signaled = frozenset() if fault == "unsignaled" else frozenset({role})
    if fault is None:
        result = observer.observe(signaled=signaled)
        assert result[role] == {**initial[role], "running": False, "healthy": False}
        assert all(result[name] == initial[name] for name in host.WRITERS - {role})
        assert sum(command[0] == "inspect" for command, _ in calls) == 2
    else:
        with pytest.raises(host.ObservationError):
            observer.observe(signaled=signaled)
    assert failed == [role]


@pytest.mark.parametrize("drift", [None, "running", "pid", "started", "restart", "name", "unknown"])
def test_preserved_never_started_candidate_requires_exact_inventory(drift):
    observer, items, _, _ = historical_fixture(approve=False)
    item = items["historical"]
    item["Config"]["Labels"]["org.opencontainers.image.revision"] = "a" * 40
    item.update(Name="/pyp-b1-failed-123-api-" + item["Id"][:12], RestartCount=0)
    item["State"].update(Status="created", Pid=0, ExitCode=0,
        StartedAt="0001-01-01T00:00:00Z", FinishedAt="0001-01-01T00:00:00Z")
    observer._retained = {item["Id"]: host.retained_peer_snapshot(item)}
    if drift == "running": item["State"].update(Running=True, Status="running")
    if drift == "pid": item["State"]["Pid"] = 123
    if drift == "started": item["State"]["StartedAt"] = "2026-12-04T00:00:00Z"
    if drift == "restart": item["RestartCount"] = 1
    if drift == "name": item["Name"] = "/unknown"
    if drift == "unknown": observer._retained = {}
    if drift:
        with pytest.raises(host.ObservationError): observer.preflight()
    else:
        assert set(observer.preflight()) == host.WRITERS
        assert item["State"]["Status"] == "created"
