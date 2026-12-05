import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from scripts import global_postgresql_publication_caller as historical
from scripts import post_b1_ui_caller as caller
from scripts import render_post_b1_ui_request as transport
from scripts.test_global_postgresql_publication_caller import SHA, TOKEN


@pytest.fixture
def approval(monkeypatch):
    request = {"sha": SHA, "candidate": "b" * 64, "program": "c" * 64,
               "run_id": 7, "attempt": 1, "token": TOKEN, "preflight": True}
    auth = caller.approval_for(request)
    run = {"head_sha": SHA, "head_branch": "main", "head_repository": {"full_name": historical.REPOSITORY},
           "path": caller.WORKFLOW, "event": "workflow_dispatch", "run_attempt": 1, "status": "in_progress",
           "display_title": "Post-B1 preflight " + SHA + " " + "b" * 64 + " " + "c" * 64}
    policy = {"id": 12, "protection_rules": [{"type": "required_reviewers", "reviewers": [
        {"type": "User", "reviewer": {"id": historical.OWNER}}]}]}
    reviews = [{"state": "approved", "environments": [{"id": 12, "name": "production"}],
                "user": {"id": historical.OWNER}}]
    responses = {"/actions/runs/7": run, "/environments/production": policy,
                 "/actions/runs/7/approvals": reviews, "/commits/main": {"sha": SHA}}
    monkeypatch.setattr(auth, "get", lambda path: deepcopy(responses[path]))
    monkeypatch.setattr(auth._ci, "verify_remote", lambda *_: None)
    return auth, responses


def test_new_gate_is_read_only_until_exact_workflow_and_review(approval):
    auth, _ = approval
    with pytest.raises(historical.CallerError): auth.authorize("load-publication", SHA, "c" * 64)
    auth.validate()
    assert auth.authorize("load-publication", SHA, "c" * 64) is True
    for action in ("apply", "apply-schema", "execute-publication", "publish-services", "reverse-publication"):
        with pytest.raises(historical.CallerError): auth.authorize(action, SHA, "c" * 64)


@pytest.mark.parametrize("drift", ["path", "sha", "branch", "title", "event", "attempt", "review", "policy"])
def test_wrong_workflow_context_cannot_authorize(approval, drift):
    auth, responses = approval
    run = responses["/actions/runs/7"]
    if drift == "path": run["path"] = historical.WORKFLOW
    if drift == "sha": run["head_sha"] = "f" * 40
    if drift == "branch": run["head_branch"] = "other"
    if drift == "title": run["display_title"] += "-changed"
    if drift == "event": run["event"] = "push"
    if drift == "attempt": run["run_attempt"] = 2
    if drift == "review": responses["/actions/runs/7/approvals"][0]["state"] = "rejected"
    if drift == "policy": responses["/environments/production"]["protection_rules"] = []
    with pytest.raises(historical.CallerError): auth.validate()


def environment():
    return {"GITHUB_SHA": SHA, "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_TOKEN": TOKEN,
            "POST_B1_CANDIDATE": "b" * 64, "POST_B1_PROGRAM": "c" * 64, "POST_B1_PREFLIGHT_ONLY": "true"}


def test_request_is_exclusive_private_transport_not_shell_or_token_output(tmp_path, capsys):
    path = tmp_path / "request.json"
    transport.render(path, environment())
    request = historical.parse_request(path.read_bytes())
    assert request["preflight"] is True and request["sha"] == SHA
    assert request["token"] == TOKEN and capsys.readouterr().out == ""
    with pytest.raises(FileExistsError): transport.render(path, environment())
    for invalid in ("yes", "true; id", ""):
        with pytest.raises(historical.CallerError):
            transport.render(tmp_path / "unused", environment() | {"POST_B1_PREFLIGHT_ONLY": invalid})


@pytest.mark.parametrize("drift", [None, "phase", "sha", "fingerprint", "run", "attempt", "duplicate", "noise"])
def test_transport_rejects_success_without_a_complete_matching_receipt(drift):
    env = environment()
    receipt = {"phase": "preflight_verified", "sha": SHA, "fingerprint": "c" * 64,
               "provenance": {"sha": SHA, "run_id": 7, "attempt": 1}}
    if drift == "phase": receipt["phase"] = "published_verified"
    if drift == "sha": receipt["sha"] = "f" * 40
    if drift == "fingerprint": receipt["fingerprint"] = "f" * 64
    if drift == "run": receipt["provenance"]["run_id"] = 9
    if drift == "attempt": receipt["provenance"]["attempt"] = 2
    raw = "post_b1_ui_receipt=" + json.dumps(receipt)
    if drift == "duplicate": raw = raw.replace('"phase":', '"phase":"preflight_verified","phase":', 1)
    if drift == "noise": raw += "\npretend success"
    if drift:
        with pytest.raises((historical.CallerError, KeyError)): transport.verify_receipt(raw, env)
    else:
        assert transport.verify_receipt(raw, env) == receipt


def test_workflows_are_manual_protected_and_keep_preflight_separate():
    root = Path(__file__).parents[1]
    for name in ("publication", "compatibility", "bundle"):
        path = root / ".github/workflows" / ("post-b1-ui-" + name + ".yml")
        data = yaml.load(path.read_text(encoding="utf8"), Loader=yaml.BaseLoader)
        assert set(data["on"]) == {"workflow_dispatch"}
        assert data["permissions"] == {}
        assert data["jobs"]["validate-source"]["if"].find("refs/heads/main") >= 0
        if name != "bundle":
            job = data["jobs"]["publish" if name == "publication" else "post-b1-schema-compatibility"]
            assert job["environment"] == "production" and "github.run_attempt == 1" in job["if"]
            assert data["concurrency"]["group"] == "global-postgresql-publication"
            text = path.read_text(encoding="utf8")
            assert "MARKINA_POST_B1_UI_SHA=$GITHUB_SHA" in text
            assert "scripts.render_post_b1_ui_request --verify-receipt" in text
    publication = yaml.load((root / caller.WORKFLOW).read_text(encoding="utf8"), Loader=yaml.BaseLoader)
    assert publication["on"]["workflow_dispatch"]["inputs"]["preflight_only"]["default"] == "true"
    bundle = (root / caller.BUNDLE_WORKFLOW).read_text(encoding="utf8")
    assert "base_sha='dc3806c2c62e12ae3a4b2d02754639d3ed501efc'" in bundle
    assert "from app.post_b1_ui_migration import verified_config; verified_config()" in bundle
    assert "from app.global_postgresql_backup_release_migration import _verified_config;" not in bundle
    assert "Schema esperado: 20261201_0133 → 20261204_0134" in bundle


def test_forced_command_is_exact_and_old_b1_pins_are_preserved():
    import hashlib
    root = Path(__file__).parents[1]
    wrapper = (root / "scripts/production-preflight-ssh-wrapper.sh").read_text(encoding="utf8")
    assert '^MARKINA_POST_B1_UI_SHA=([0-9a-f]{40})$' in wrapper
    for file, constant in (("scripts/post_b1_ui_caller.py", "POST_B1_UI_CALLER_BLOB_SHA"),
                            ("scripts/launch_post_b1_ui.sh", "POST_B1_UI_LAUNCHER_BLOB_SHA")):
        content = (root / file).read_text(encoding="utf8").encode("utf8")
        digest = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        assert f'{constant}="{digest}"' in wrapper
    assert 'B1_CALLER_BLOB_SHA="d885b1311e7d8294153b8e30a01c68ebccc7ba52"' in wrapper


@pytest.mark.parametrize("kind", ["compatibility", "restore"])
@pytest.mark.parametrize("drift", [None, "workflow", "job", "failed_job", "schema", "sha", "attempt", "cleanup", "review"])
def test_evidence_requires_its_own_protected_job_and_exact_schema(approval, monkeypatch, kind, drift):
    from scripts import production_app_preflight_support as support
    auth, responses = approval
    auth.validate()
    head = "20261204_0134" if kind == "compatibility" else "20261201_0133"
    evidence = {"status": "validated", "cleanup": "verified", "schema_head": head,
                "provenance": {"run_id": 8, "attempt": 1, "sha": SHA}}
    if kind == "restore":
        evidence["provenance"]["receipt"] = {
            "run_id": "8", "attempt": "1", "sha": SHA, "status": "validated", "error_code": "",
            "snapshot_id": "a" * 64, "snapshot_created_at_utc": "2026-12-04T12:00:00.000Z",
            "archive_sha256": "b" * 64, "archive_size_bytes": 4096,
            "target_identity": "pyp-global-pg-restore-8-1", "started_at_utc": "2026-12-04T12:01:00.000Z",
            "completed_at_utc": "2026-12-04T12:02:00.000Z", "duration_ms": 60000,
            "postgres_version": "17.11", "schema_head": head, "cleanup": "verified"}
    workflow = caller.COMPATIBILITY_WORKFLOW if kind == "compatibility" else ".github/workflows/production-app-compose-bridge-install.yml"
    job = "post-b1-schema-compatibility" if kind == "compatibility" else "production-app-compose-bridge-install"
    responses["/actions/runs/8"] = dict(responses["/actions/runs/7"], path=workflow,
                                       status="completed", conclusion="success")
    responses["/actions/runs/8/approvals"] = deepcopy(responses["/actions/runs/7/approvals"])
    jobs = [{"name": job, "status": "completed", "conclusion": "success"}]
    monkeypatch.setattr(auth._ci, "paginate", lambda *_: deepcopy(jobs))
    if drift == "workflow": responses["/actions/runs/8"]["path"] = historical.WORKFLOW
    if drift == "job": jobs[0]["name"] = "generic CI"
    if drift == "failed_job": jobs[0]["conclusion"] = "failure"
    if drift == "schema":
        evidence["schema_head"] = "20261113_0126"
        if kind == "restore": evidence["provenance"]["receipt"]["schema_head"] = "20261113_0126"
    if drift == "sha": evidence["provenance"]["sha"] = "f" * 40
    if drift == "attempt": evidence["provenance"]["attempt"] = 2
    if drift == "cleanup": evidence["cleanup"] = "unverified"
    if drift == "review": responses["/actions/runs/8/approvals"][0]["state"] = "rejected"
    if drift:
        with pytest.raises((historical.CallerError, support.SupportError)):
            auth.authenticate(kind, evidence, SHA)
    else:
        assert auth.authenticate(kind, evidence, SHA) is True


@pytest.mark.parametrize("drift", [None, "missing_proof", "wrong_head", "failed_claim", "cleanup"])
def test_compatibility_transport_demands_all_three_retained_image_proofs(drift):
    roles = ("face-search-worker", "face-index-worker", "face-maintenance-worker")
    env = environment() | {"POST_B1_COMPATIBILITY": "d" * 64}
    value = {"sha": SHA, "status": "validated", "cleanup": "verified", "schema_head": "20261204_0134",
             "provenance": {"sha": SHA, "run_id": 7, "attempt": 1},
             "images": {r: "sha256:" + "b" * 64 for r in roles},
             "proofs": {r: {"schema_head": "20261204_0134", "tables": 136, "empty_claim": True} for r in roles}}
    if drift == "missing_proof": del value["proofs"][roles[0]]
    if drift == "wrong_head": value["proofs"][roles[0]]["schema_head"] = "20261201_0133"
    if drift == "failed_claim": value["proofs"][roles[0]]["empty_claim"] = False
    if drift == "cleanup": value["cleanup"] = "unverified"
    raw = "post_b1_ui_receipt=" + json.dumps(value)
    if drift:
        with pytest.raises((historical.CallerError, KeyError)): transport.verify_receipt(raw, env)
    else:
        assert transport.verify_receipt(raw, env) == value


@pytest.mark.skipif(sys.platform != "linux", reason="real POSIX forced-command boundary")
@pytest.mark.parametrize("kind", ["valid", "tampered", "extra_argument", "shell_suffix"])
def test_post_b1_forced_command_keeps_json_stdin_and_rejects_command_drift(tmp_path, kind):
    root = Path(__file__).parents[1]
    tools = tmp_path / "bin"
    tools.mkdir()
    payload = tmp_path / "launcher.sh"
    launcher = (root / "scripts/launch_post_b1_ui.sh").read_text(encoding="utf8")
    payload.write_text(launcher + ("echo unreviewed\n" if kind == "tampered" else ""), encoding="utf8")
    wrapper = tmp_path / "wrapper.sh"
    wrapper.write_text((root / "scripts/production-preflight-ssh-wrapper.sh").read_text(encoding="utf8")
                       .replace("/opt/markina-gallery", str(tmp_path)), encoding="utf8")
    commands = {
        "curl": "import sys,pathlib\nsys.stdout.buffer.write(pathlib.Path(" + repr(str(payload)) + ").read_bytes())",
        "git": "import sys,hashlib\nb=sys.stdin.buffer.read();print(hashlib.sha1(b'blob '+str(len(b)).encode()+b'\\0'+b).hexdigest())",
        "bash": "import sys,json\nprint(json.dumps({'argv':sys.argv[1:],'data':json.load(sys.stdin)}))"}
    for name, content in commands.items():
        executable = tools / name
        executable.write_text("#!" + sys.executable + "\n" + content + "\n", encoding="utf8")
        executable.chmod(0o700)
    command = "MARKINA_POST_B1_UI_SHA=" + SHA
    if kind == "extra_argument": command += " other"
    if kind == "shell_suffix": command += "; echo unreviewed"
    value = {"sha": SHA, "token": "synthetic-$(must-remain-data)"}
    result = subprocess.run(["/bin/bash", str(wrapper)], input=json.dumps(value), text=True,
        env={**os.environ, "PATH": str(tools) + os.pathsep + os.environ["PATH"], "SSH_ORIGINAL_COMMAND": command},
        capture_output=True, timeout=15, check=False)
    if kind == "valid":
        assert result.returncode == 0, result.stderr
        observed = json.loads(result.stdout)
        assert observed["data"] == value and observed["argv"][1] == launcher.rstrip("\n")
        source = (root / "scripts/post_b1_ui_caller.py").read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
        assert observed["argv"][2:] == ["--", SHA, digest]
        assert value["token"] not in json.dumps(observed["argv"])
    else:
        assert result.returncode != 0 and value["token"] not in result.stdout + result.stderr


@pytest.mark.parametrize("drift", [None, "source_program", "source_sha", "source_phase", "bundle_workflow", "source_review"])
def test_binding_authenticates_b1_source_and_new_bundle_before_any_mutable_phase(approval, drift):
    from types import SimpleNamespace

    from scripts import post_b1_ui_release as post
    auth, responses = approval
    auth.validate()
    source = {"sha": post.PUBLISHED_B1_SHA, "candidate": "d" * 64, "program": "e" * 64, "run_id": 10}
    responses["/actions/runs/10"] = dict(responses["/actions/runs/7"], head_sha=source["sha"],
        path=historical.WORKFLOW, status="completed", conclusion="success",
        display_title="B1 apply " + source["sha"] + " " + source["candidate"] + " " + source["program"])
    responses["/actions/runs/10/approvals"] = deepcopy(responses["/actions/runs/7/approvals"])
    responses["/actions/runs/9"] = dict(responses["/actions/runs/7"], path=caller.BUNDLE_WORKFLOW,
                                       status="completed", conclusion="success")
    responses["/environments/global-backup-release"] = deepcopy(responses["/environments/production"]) | {"id": 13}
    responses["/actions/runs/9/approvals"] = [{"state": "approved", "user": {"id": historical.OWNER},
        "environments": [{"id": 13, "name": "global-backup-release"}]}]
    executor = object.__new__(post.PostB1Executor)
    executor._program = SimpleNamespace(fingerprint="c" * 64, payload={"sha": SHA, "run_id": 9, "published_source": source})
    executor._maintenance = SimpleNamespace(fingerprint="d" * 64)
    executor._drain = SimpleNamespace(fingerprint="e" * 64)
    if drift == "source_program": responses["/actions/runs/10"]["display_title"] += "changed"
    if drift == "source_sha": responses["/actions/runs/10"]["head_sha"] = SHA
    if drift == "source_phase": responses["/actions/runs/10"]["status"] = "in_progress"
    if drift == "bundle_workflow": responses["/actions/runs/9"]["path"] = historical.WORKFLOW
    if drift == "source_review": responses["/actions/runs/10/approvals"][0]["state"] = "rejected"
    if drift:
        with pytest.raises(historical.CallerError): auth.bind(executor)
    else:
        auth.bind(executor)
        assert auth.authorize("preflight-publication", SHA, "c" * 64) is True
    for operation in ("execute-publication", "apply-schema", "apply", "quiesce", "publish-services"):
        with pytest.raises(historical.CallerError): auth.authorize(operation, SHA, "c" * 64)


def test_pinned_entry_uses_selected_git_objects_and_restores_checkout_modules():
    root = Path(__file__).parents[1]
    before = sys.modules["scripts"]
    reads = []
    def read(*args):
        assert args[:2] == ("cat-file", "blob") and args[2].startswith(SHA + ":scripts/")
        reads.append(args[2])
        path = args[2].split(":", 1)[1]
        if path == "scripts/post_b1_ui_caller.py":
            # Remote/API execution is the external boundary. The loaded entry
            # must still import the real fixed adapter through its new loader.
            return b"def execute_request(request):\n from scripts.post_b1_ui_release import SCHEMA_FINAL\n return {'schema':SCHEMA_FINAL,'sha':request['sha']}\n"
        return (root / path).read_bytes()
    result = caller.execute_pinned(historical, SHA, {"sha": SHA}, read)
    assert result == {"schema": "20261204_0134", "sha": SHA}
    assert sys.modules["scripts"] is before
    assert {path for path in reads if "post_b1_ui" in path} == {
        SHA + ":scripts/" + name + ".py" for name in
        ("post_b1_ui_caller", "post_b1_ui_release", "post_b1_ui_compatibility")}


@pytest.mark.parametrize("mode", ["inventory", "apply"])
def test_recovery_transport_separates_read_only_from_fingerprint_approval(tmp_path, mode):
    inputs = environment() | {"POST_B1_PREFLIGHT_ONLY": "false", "POST_B1_RECOVERY_MODE": mode,
                              "POST_B1_FAILED_RUN_ID": "42", "POST_B1_RECOVERY_FINGERPRINT": "d" * 64}
    path = tmp_path / "recovery.json"
    transport.render(path, inputs)
    request = caller.parse_post_b1_request(path.read_bytes(), historical)
    assert request["failed_run_id"] == 42 and request["recovery_mode"] == mode
    assert request["recovery_fingerprint"] == ("d" * 64 if mode == "apply" else None)
    assert "preflight" not in request
    receipt = {"sha": SHA, "provenance": {"sha": SHA, "run_id": 7, "attempt": 1},
               "phase": "recovered_verified" if mode == "apply" else "recovery_inventory_verified",
               "fingerprint": "d" * 64, "candidate_count": 3}
    assert transport.verify_receipt("post_b1_ui_receipt=" + json.dumps(receipt), inputs) == receipt
    receipt["phase"] = "published_verified"
    with pytest.raises(historical.CallerError):
        transport.verify_receipt("post_b1_ui_receipt=" + json.dumps(receipt), inputs)
    if mode == "apply":
        inputs["POST_B1_RECOVERY_FINGERPRINT"] = "none"
        with pytest.raises(historical.CallerError):
            transport.render(tmp_path / "invalid.json", inputs)


def test_recovery_workflow_is_dispatch_only_and_uses_production_environment():
    path = Path(__file__).resolve().parents[1] / caller.RECOVERY_WORKFLOW
    workflow = yaml.load(path.read_text(encoding="utf8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert workflow["jobs"]["recover"]["environment"] == "production"
    assert workflow["concurrency"]["group"] == "global-postgresql-publication"
    assert workflow["on"]["workflow_dispatch"]["inputs"]["mode"]["options"] == ["inventory", "apply"]


@pytest.mark.parametrize("mode", ["inventory", "apply"])
def test_recovery_gate_binds_the_failed_run_and_never_grants_publication(approval, monkeypatch, mode):
    from types import SimpleNamespace

    auth, responses = approval
    request = auth._request
    request.pop("preflight")
    fingerprint = "d" * 64 if mode == "apply" else None
    request.update(recovery_mode=mode, failed_run_id=42, recovery_fingerprint=fingerprint)
    running = responses["/actions/runs/7"]
    running.update(path=caller.RECOVERY_WORKFLOW,
                   display_title=f"Post-B1 recovery {mode} {SHA} {'b' * 64} {'c' * 64} 42 {fingerprint or 'none'}")
    prior = dict(running, path=caller.WORKFLOW, status="completed", conclusion="failure",
                 display_title=f"Post-B1 apply {SHA} {'b' * 64} {'c' * 64}")
    responses["/actions/runs/42"] = prior
    responses["/actions/runs/42/approvals"] = responses["/actions/runs/7/approvals"]
    auth.validate()
    monkeypatch.setattr(auth, "bind", lambda executor: None)
    executor = SimpleNamespace(_load=lambda: ({}, {"publication_run_id": 41}))
    with pytest.raises(historical.CallerError):
        auth.bind_recovery(executor)
    executor._load = lambda: ({}, {"publication_run_id": 42})
    auth.bind_recovery(executor)
    if mode == "apply":
        assert auth.authorize("apply-recovery", SHA, fingerprint)
        assert auth.authorize("reverse-recovery", SHA, fingerprint)
        with pytest.raises(historical.CallerError):
            auth.authorize("apply-recovery", SHA, "e" * 64)
    else:
        assert auth.authorize("inventory-recovery", SHA, "c" * 64)
        with pytest.raises(historical.CallerError):
            auth.authorize("apply-recovery", SHA, "d" * 64)
    for operation in ("apply", "publish-services", "execute-publication"):
        with pytest.raises(historical.CallerError):
            auth.authorize(operation, SHA, "c" * 64)
