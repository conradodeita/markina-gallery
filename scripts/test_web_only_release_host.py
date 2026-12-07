"""Synthetic Docker/approval boundaries for the protected web-only adapter."""

import io
import json
import re
from copy import deepcopy
from types import SimpleNamespace

import pytest

pytest.importorskip("fcntl")

from scripts import owner_wallet_release_docker as primitives
from scripts import web_only_release_host as host
from scripts.test_web_only_release_contract import ContractTests
from scripts.web_only_release_approval import WORKFLOW, WebApproval

OLD = "a" * 64
NEW = "b" * 64
OLD_IMAGE = "sha256:" + "c" * 64
NEW_IMAGE = "sha256:" + "d" * 64
FP = "e" * 64


@pytest.mark.parametrize("project", ["markina-gallery", "markina-gallery-app-54decb99848c77d4f55ccf3908da45a8"])
def test_inventory_preserves_project_identity_from_previous_release(monkeypatch, tmp_path, project):
    _, manifest = ContractTests().artifact(tmp_path)
    original = {"Id": OLD, "Image": OLD_IMAGE, "Name": "/markina-gallery-web-1", "RestartCount": 0,
                "Config": {"Labels": {"com.docker.compose.project": project, "com.docker.compose.service": "web"}},
                "HostConfig": {}, "Mounts": [], "NetworkSettings": {"Networks": {}},
                "State": {"Running": True, "StartedAt": "unchanged", "Health": {"Status": "healthy"}}}
    candidate = {"Id": manifest["image_id"], "Os": "linux", "Architecture": "arm64", "Config": {"Labels": {
        "org.opencontainers.image.revision": manifest["product_sha"], "com.markina-gallery.build-target": "web"}}}
    monkeypatch.setattr(host, "containers", lambda: {OLD: original})
    monkeypatch.setattr(host, "image", lambda name: candidate if name == manifest["tag"] else {
        "Config": {"Labels": {"org.opencontainers.image.revision": "c" * 40}}})
    monkeypatch.setattr(host, "source_scope", lambda *_: None)
    monkeypatch.setattr(host, "http_health", lambda: None)
    seen = []

    def model(bridge, role, item, *args):
        seen.append((role, item["Config"]["Labels"]["com.docker.compose.project"]))
        return {}, {}, {}

    monkeypatch.setattr(host, "prepare_service_model", model)
    adapter = host.WebHost(SimpleNamespace(selection={"support_sha": manifest["support_sha"]}))
    plan, observed = adapter.observe_web(manifest)
    assert observed is original
    assert seen == [("web", project)]
    assert observed["Config"]["Labels"]["com.docker.compose.project"] == project
    assert plan["source"]["original"] == host.bridge.adoption_runtime_binding({"web": original})["web"]


@pytest.mark.parametrize("project,role", [("other-project", "web"), ("markina-gallery-other", "web"),
                                        ("markina-gallery-app-short", "web"), ("markina-gallery", "api")])
def test_inventory_rejects_foreign_or_malformed_project_and_other_role(monkeypatch, project, role):
    original = {"Name": "/markina-gallery-web-1", "Config": {"Labels": {
        "com.docker.compose.project": project, "com.docker.compose.service": role}}}
    monkeypatch.setattr(host, "containers", lambda: {OLD: original})
    monkeypatch.setattr(host, "image", lambda *_: pytest.fail("must reject before image/model access"))
    with pytest.raises(ValueError):
        host.WebHost(None).observe_web({})


def web_fixture(monkeypatch):
    events = []
    legacy = "wallet-receipt"
    state = {OLD: {"Id": OLD, "Image": OLD_IMAGE, "Name": "/web", "Config": {},
                   "State": {"Running": True}, "HostConfig": {}, "Mounts": [], "NetworkSettings": {}}}
    journal = SimpleNamespace(fingerprint=FP, record=lambda event, detail: events.append((event, detail)))

    def run(*args, **kwargs):
        op, *values = args
        if op == "inspect":
            return json.dumps([state[values[0]]]).encode()
        if op == "ps":
            pattern = values[-1].removeprefix("name=")
            return b"occupied" if any(re.fullmatch(pattern, item["Name"]) for item in state.values()) else b""
        events.append(("docker", args))
        if op == "stop":
            state[values[-1]]["State"]["Running"] = False
        elif op == "start":
            state[values[0]]["State"]["Running"] = True
        elif op == "rename":
            state[values[0]]["Name"] = "/" + values[1]
        else:
            pytest.fail("unexpected effect")
        return b""

    def create(name, body):
        events.append(("docker", ("create", name)))
        state[NEW] = {"Id": NEW, "Image": body["Image"], "Name": "/" + name,
                      "Config": {"Labels": deepcopy(body["Labels"])}, "RestartCount": 0,
                      "State": {"Running": False, "Health": {"Status": "healthy"}}}
        return NEW

    def prove(role, model, document, item, image):
        assert role == "web" and item["Config"]["Labels"][primitives.RELEASE_LABEL] == legacy
        assert item["Config"]["Labels"][host.WEB_LABEL] == "previous-web-receipt"

    monkeypatch.setattr(primitives, "lifecycle_configuration", lambda _: "lifecycle")
    monkeypatch.setattr(primitives.bridge, "_prove_service_model_fields", prove)
    prepared = {"name": "web", "retained": "pyp-web-retained-test", "image": {"Id": NEW_IMAGE},
                "body": {"Image": NEW_IMAGE, "Labels": {"com.docker.compose.service": "web",
                         primitives.RELEASE_LABEL: legacy, host.WEB_LABEL: FP}},
                "document": {"services": {"web": {"labels": {host.WEB_LABEL: "previous-web-receipt"}}}}}
    source = {"original": primitives.bridge.adoption_runtime_binding({"web": state[OLD]})["web"],
              "original_lifecycle": "lifecycle", "candidate_image": NEW_IMAGE}
    effects = host.WebEffects(lambda: None, journal, run=run, create=create)
    return effects, state, events, prepared, source


def test_web_switch_preserves_legacy_marker_records_id_and_recovers_same_container(monkeypatch):
    effects, state, events, prepared, source = web_fixture(monkeypatch)
    assert effects.replace("web", source, prepared) == NEW
    assert effects.healthy("web", NEW, prepared)
    assert events.index(("web_candidate_identified", NEW)) < events.index(("web_start_attempted", NEW))
    effects.restore("web", source, "web", prepared["retained"], NEW)
    assert state[OLD]["State"]["Running"] and state[OLD]["Name"] == "/web"
    assert not state[NEW]["State"]["Running"]
    assert state[NEW]["Config"]["Labels"][primitives.RELEASE_LABEL] == "wallet-receipt"
    assert all(action[0] in {"stop", "rename", "start", "create"} for kind, action in events if kind == "docker")


def test_api_is_rejected_before_effects(monkeypatch):
    effects, _, events, prepared, source = web_fixture(monkeypatch)
    for call in [lambda: effects.replace("api", source, prepared),
                 lambda: effects.healthy("api", NEW, prepared),
                 lambda: effects.restore("api", source, "api", "retained", NEW)]:
        with pytest.raises(ValueError, match="role_invalid"):
            call()
    assert events == []


def test_occupied_name_blocks_before_stop(monkeypatch):
    effects, state, events, prepared, source = web_fixture(monkeypatch)
    state["unexpected"] = {"Name": "/" + prepared["retained"]}
    with pytest.raises(ValueError):
        effects.replace("web", source, prepared)
    assert state[OLD]["State"]["Running"] and events == []


def test_candidate_health_failure_does_not_trigger_unapproved_recovery(monkeypatch):
    effects, state, events, prepared, source = web_fixture(monkeypatch)
    effects.replace("web", source, prepared)
    state[NEW]["State"]["Health"]["Status"] = "unhealthy"
    assert effects.healthy("web", NEW, prepared, timeout=0) is False
    assert state[NEW]["State"]["Running"] and not state[OLD]["State"]["Running"]
    assert not any(event.startswith("web_restore") for event, _ in events)


def test_peer_configuration_restart_health_and_new_container_drift_are_rejected(monkeypatch):
    item = {"Id": OLD, "Image": OLD_IMAGE, "Name": "/api", "Config": {"secret": "never-print"},
            "HostConfig": {}, "Mounts": [], "NetworkSettings": {}, "RestartCount": 0,
            "State": {"StartedAt": "start", "Status": "running", "Running": True, "Health": {"Status": "healthy"}}}
    baseline = {OLD: item}
    expected = host.peers(baseline, set())
    assert "never-print" not in json.dumps(expected)
    adapter = host.WebHost(None)
    monkeypatch.setattr(adapter, "_assert_locked", lambda: None)
    plan = {"source": {"original": {"container_id": NEW}}, "peers": expected}
    for field in ("config", "start", "health", "new"):
        current = deepcopy(baseline)
        if field == "config":
            current[OLD]["Config"]["changed"] = True
        elif field == "start":
            current[OLD]["State"]["StartedAt"] = "restarted"
        elif field == "health":
            current[OLD]["State"]["Health"]["Status"] = "unhealthy"
        else:
            current[NEW_IMAGE] = deepcopy(item) | {"Id": NEW_IMAGE}
        monkeypatch.setattr(host, "containers", lambda current=current: current)
        with pytest.raises(ValueError, match="peers_changed"):
            adapter.preserved(plan)


def approval_fixture(monkeypatch, tmp_path):
    _, manifest = ContractTests().artifact(tmp_path)
    request = {"support_sha": "b" * 40, "run_id": 84, "token": "synthetic", "operation": "publish",
               "manifest": manifest, "release": FP, "approval": FP}
    approval = WebApproval(request)
    monkeypatch.setattr(approval._ci, "verify_remote", lambda *args: None)
    reviewed = []
    monkeypatch.setattr(approval, "_review", lambda *args: reviewed.append(args))
    base = {"head_sha": request["support_sha"], "head_branch": "main", "head_repository": {
        "full_name": "conradodeita/markina-gallery"}, "path": WORKFLOW, "event": "workflow_dispatch", "run_attempt": 1}
    responses = {
        "/actions/runs/84": base | {"status": "in_progress", "display_title": f"Web only publish {'a' * 40} {FP}"},
        "/actions/runs/42": base | {"status": "completed", "conclusion": "success",
                                   "display_title": f"Web only build {'a' * 40} none"},
        "/actions/runs/42/artifacts?per_page=100": {"total_count": 1, "artifacts": [
            {"name": f"web-only-{'a' * 40}-42", "expired": False}]},
        "/commits/main": {"sha": request["support_sha"]},
    }
    monkeypatch.setattr(approval, "get", responses.__getitem__)
    return approval, responses, reviewed


def test_approval_binds_exact_main_product_build_title_and_owner_review(monkeypatch, tmp_path):
    approval, _, reviewed = approval_fixture(monkeypatch, tmp_path)
    approval.validate()
    approval.check()
    assert reviewed == [(84, "production")]


@pytest.mark.parametrize("field,value", [("run_attempt", 2), ("head_branch", "other"),
                                         ("path", ".github/workflows/owner-wallet-api-web-publication.yml"),
                                         ("display_title", "Web only publish different")])
def test_approval_rejects_wrong_run(monkeypatch, tmp_path, field, value):
    approval, responses, _ = approval_fixture(monkeypatch, tmp_path)
    responses["/actions/runs/84"][field] = value
    with pytest.raises(ValueError):
        approval.validate()


def test_unknown_create_id_blocks_recovery_without_effects(monkeypatch, tmp_path):
    directory = tmp_path / "state"
    directory.mkdir(mode=0o700)
    journal = host.ReleaseJournal(directory, FP)
    journal.begin({"profile": host.PROFILE})
    journal.record("web_create_attempted", "web")
    monkeypatch.setattr(host, "STATE", directory)
    monkeypatch.setattr(host, "containers", lambda: pytest.fail("must reject before Docker"))
    with pytest.raises(ValueError, match="candidate_identity_uncertain"):
        host.WebHost(None).recovery_inventory(FP)


def test_inventory_dispatch_never_acquires_lock_or_writes_state(monkeypatch, tmp_path, capsys):
    _, manifest = ContractTests().artifact(tmp_path)
    request = {"support_sha": "b" * 40, "run_id": 84, "token": "synthetic", "operation": "inventory",
               "manifest": manifest, "release": "none", "approval": "none"}
    monkeypatch.setattr(host.sys, "stdin", SimpleNamespace(buffer=io.BytesIO((json.dumps(request) + "\n").encode())))
    monkeypatch.setattr(WebApproval, "validate", lambda self: None)
    monkeypatch.setattr(host, "STATE", tmp_path / "absent-state")
    monkeypatch.setattr(host.WebHost, "lock", lambda _: pytest.fail("inventory cannot acquire/create lock"))
    monkeypatch.setattr(host.WebHost, "observe_web", lambda *_: ({"profile": host.PROFILE}, None))
    assert host.main("b" * 40) == 0
    assert not host.STATE.exists()
    assert json.loads(capsys.readouterr().out)["status"] == "inventoried"


def test_runtime_drift_blocks_publish_before_journal_and_stop(monkeypatch, tmp_path):
    adapter = host.WebHost(SimpleNamespace(check=lambda: None))
    monkeypatch.setattr(adapter, "_assert_locked", lambda: None)
    monkeypatch.setattr(host, "STATE", tmp_path / "absent-state")
    monkeypatch.setattr(adapter, "observe_web", lambda _: ({"runtime": "changed"}, None))
    monkeypatch.setattr(host, "prepare_replacement", lambda *_: pytest.fail("must reject before preparation"))
    with pytest.raises(ValueError, match="approved_inventory_changed"):
        adapter.publish({}, FP)
    assert not host.STATE.exists()


@pytest.mark.parametrize("corrupt", [False, True])
def test_stage_loads_only_verified_archive_and_never_changes_containers(monkeypatch, tmp_path, corrupt):
    path, manifest = ContractTests().artifact(tmp_path)
    authorized = SimpleNamespace(check=lambda: None, selection={
        "approval": host.digest(manifest), "support_sha": manifest["support_sha"]})
    adapter = host.WebHost(authorized)
    monkeypatch.setattr(adapter, "_assert_locked", lambda: None)
    monkeypatch.setattr(host, "STATE", tmp_path / "absent-state")
    original = {"Id": OLD, "Image": OLD_IMAGE, "Name": "/" + host.WEB_NAME, "Config": {},
                "RestartCount": 0, "State": {"StartedAt": "start", "Status": "running", "Running": True}}
    monkeypatch.setattr(host, "containers", lambda: {OLD: original})
    monkeypatch.setattr(host, "source_scope", lambda *_: None)
    monkeypatch.setattr(host.shutil, "disk_usage", lambda _: SimpleNamespace(free=1024 ** 4))
    candidate = {"Id": manifest["image_id"], "Os": "linux", "Architecture": "arm64", "Config": {"Labels": {
        "org.opencontainers.image.revision": manifest["product_sha"], "com.markina-gallery.build-target": "web"}}}
    monkeypatch.setattr(host, "image", lambda name: candidate if name == manifest["tag"] else {
        "Config": {"Labels": {"org.opencontainers.image.revision": "c" * 40}}})
    effects = []

    def docker(*args, **kwargs):
        if args[0] == "info":
            return str(tmp_path).encode()
        if args[:2] == ("image", "ls"):
            return b""
        assert args[0] == "load"
        effects.append("image-import")
        return b""

    monkeypatch.setattr(host, "docker", docker)
    content = path.read_bytes()
    if corrupt:
        content = bytes([content[0] ^ 1]) + content[1:]
        with pytest.raises(ValueError, match="archive_hash_invalid"):
            adapter.stage(manifest, io.BytesIO(content))
        assert effects == []
    else:
        assert adapter.stage(manifest, io.BytesIO(content))["status"] == "staged_verified"
        assert effects == ["image-import"]
    assert not host.STATE.exists()
