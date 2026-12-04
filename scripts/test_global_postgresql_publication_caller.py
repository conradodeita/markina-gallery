"""Contratos do canal B1; GitHub/SSH/host são fronteiras sintéticas."""
import hashlib
import importlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import global_postgresql_publication_caller as caller
from scripts import render_global_postgresql_publication_request as renderer

SHA = "a" * 40
TOKEN = "synthetic-private-token"


def request():
    return {"sha": SHA, "candidate": "b" * 64, "program": "c" * 64,
            "run_id": 7, "attempt": 1, "token": TOKEN}


@pytest.fixture
def approved(monkeypatch):
    auth = caller.GitHubApproval(request())
    run = {"head_sha": SHA, "head_branch": "main", "head_repository": {"full_name": caller.REPOSITORY},
           "path": caller.WORKFLOW, "event": "workflow_dispatch", "run_attempt": 1, "status": "in_progress",
           "display_title": "B1 apply " + SHA + " " + "b" * 64 + " " + "c" * 64}
    policy = {"id": 12, "protection_rules": [{"type": "required_reviewers", "reviewers": [
        {"type": "User", "reviewer": {"id": caller.OWNER}}]}]}
    review = [{"state": "approved", "environments": [{"id": 12, "name": "production"}],
               "user": {"id": caller.OWNER}}]
    bundle_review = [{"state": "approved", "environments": [{"id": 13, "name": "global-backup-release"}], "user": {"id": caller.OWNER}}]
    responses = {"/actions/runs/7": run, "/environments/production": policy,
                 "/environments/global-backup-release": {**deepcopy(policy), "id": 13},
                 "/actions/runs/7/approvals": review, "/commits/main": {"sha": SHA}}
    monkeypatch.setattr(auth, "get", lambda path: deepcopy(responses[path]))
    verified = []
    monkeypatch.setattr(auth._ci, "verify_remote", lambda sha, token: verified.append((sha, token)))
    return SimpleNamespace(auth=auth, responses=responses, verified=verified, run=run, policy=policy, review=review, bundle_review=bundle_review)


def test_authorization_requires_remote_validation_then_exact_phase_and_sha(approved):
    setup = approved
    with pytest.raises(caller.CallerError): setup.auth.authorize("load-publication", SHA, "c" * 64)
    setup.auth.validate()
    assert setup.verified == [(SHA, TOKEN)]
    assert setup.auth.authorize("load-publication", SHA, "c" * 64) is True
    for operation, sha, fp in (("apply", SHA, "c" * 64), ("load-publication", "f" * 40, "c" * 64),
                                ("load-publication", SHA, "d" * 64)):
        with pytest.raises(caller.CallerError): setup.auth.authorize(operation, sha, fp)
    setup.responses["/commits/main"]["sha"] = "d" * 40
    with pytest.raises(caller.CallerError): setup.auth.authorize("load-publication", SHA, "c" * 64)
    assert TOKEN not in repr(setup.auth)


@pytest.mark.parametrize("kind", ["title", "sha", "attempt", "event", "repository", "reviewer", "rejected", "policy"])
def test_remote_approval_cannot_be_replaced_by_json_boolean(approved, kind):
    setup = approved
    if kind == "title": setup.run["display_title"] += "other-program"
    if kind == "sha": setup.run["head_sha"] = "f" * 40
    if kind == "attempt": setup.run["run_attempt"] = 2
    if kind == "event": setup.run["event"] = "push"
    if kind == "repository": setup.run["head_repository"]["full_name"] = "other/repo"
    if kind == "reviewer": setup.review[0]["user"]["id"] = 99
    if kind == "rejected": setup.review[0]["state"] = "rejected"
    if kind == "policy": setup.policy["protection_rules"] = []
    with pytest.raises(caller.CallerError): setup.auth.validate()
    with pytest.raises(caller.CallerError): setup.auth.authorize("load-publication", SHA, "c" * 64)


def test_compatibility_needs_dedicated_successful_job_not_generic_green_ci(approved, monkeypatch):
    setup = approved; setup.auth.validate()
    evidence = {"status": "validated", "schema_head": "20261201_0133", "cleanup": "verified",
                "provenance": {"run_id": 8, "attempt": 1, "sha": SHA}}
    setup.responses["/actions/runs/8"] = dict(setup.run, path=".github/workflows/global-postgresql-compatibility.yml",
                                            status="completed", conclusion="success")
    setup.responses["/actions/runs/8/approvals"] = setup.review
    jobs = [{"name": "backend", "status": "completed", "conclusion": "success"}]
    monkeypatch.setattr(setup.auth._ci, "paginate", lambda *_: jobs)
    with pytest.raises(caller.CallerError): setup.auth.authenticate("compatibility", evidence, SHA)
    jobs[0]["name"] = "b1-facial-schema-compatibility"
    assert setup.auth.authenticate("compatibility", evidence, SHA) is True
    jobs[0]["conclusion"] = "failure"
    with pytest.raises(caller.CallerError): setup.auth.authenticate("compatibility", evidence, SHA)


def test_phase_binding_requires_completed_approved_bundle_run(approved):
    setup = approved; setup.auth.validate()
    executor = SimpleNamespace(_program=SimpleNamespace(fingerprint="c" * 64, payload={"sha": SHA, "run_id": 9}),
        _maintenance=SimpleNamespace(fingerprint="d" * 64), _drain=SimpleNamespace(fingerprint="e" * 64))
    setup.responses["/actions/runs/9"] = dict(setup.run, path=".github/workflows/global-postgresql-backup-release.yml",
                                            status="completed", conclusion="success")
    setup.responses["/actions/runs/9/approvals"] = setup.bundle_review
    setup.auth.bind(executor)
    assert setup.auth.authorize("apply", SHA, "d" * 64) is True
    assert setup.auth.authorize("execute-publication", SHA, "c" * 64) is True
    setup.responses["/actions/runs/9"]["conclusion"] = "failure"
    with pytest.raises(caller.CallerError): setup.auth.bind(executor)


def test_compatibility_approval_cannot_authorize_publication(approved, monkeypatch):
    setup = approved
    value = {key: entry for key, entry in request().items() if key not in {"candidate", "program"}}
    value["compatibility"] = "f" * 64
    assert caller.parse_request(json.dumps(value).encode()) == value
    auth = caller.GitHubApproval(value)
    monkeypatch.setattr(auth, "get", setup.auth.get)
    setup.run.update(path=caller.COMPATIBILITY_WORKFLOW, display_title="B1 compatibility " + SHA + " " + "f" * 64)
    auth.validate()
    setup.responses["/actions/runs/9"] = dict(setup.run, path=".github/workflows/global-postgresql-backup-release.yml",
                                            status="completed", conclusion="success")
    setup.responses["/actions/runs/9/approvals"] = setup.bundle_review
    proof = SimpleNamespace(plan={"sha": SHA}, fingerprint="e" * 64)
    auth.bind_compatibility(proof, 9)
    assert auth.authorize("prove-compatibility", SHA, "e" * 64) is True
    with pytest.raises(caller.CallerError): auth.authorize("execute-publication", SHA, "e" * 64)
    with pytest.raises(caller.CallerError): caller.parse_request(json.dumps(value | {"program": "c" * 64}).encode())


def test_restore_reuses_parser_and_refuses_engine_or_tool_drift(approved, monkeypatch):
    from scripts import production_app_preflight_support as support
    setup = approved; setup.auth.validate()
    evidence = {"status": "validated", "schema_head": "20261113_0126", "provenance": {
        "run_id": 10, "attempt": 1, "sha": "f" * 40,
        "receipt": {"status": "validated", "schema_head": "20261113_0126", "cleanup": "verified"}}}
    setup.responses["/actions/runs/10"] = dict(setup.run, head_sha="f" * 40, status="completed", conclusion="success",
        path=".github/workflows/production-app-compose-bridge-install.yml")
    setup.responses["/environments/production"] = setup.policy
    setup.responses["/actions/runs/10/approvals"] = [{"state": "approved", "user": {"id": caller.OWNER},
                                                   "environments": [{"id": 12, "name": "production"}]}]
    monkeypatch.setattr(setup.auth._ci, "paginate", lambda *_: [{"name": "production-app-compose-bridge-install",
                        "status": "completed", "conclusion": "success"}])
    parsed = []
    monkeypatch.setattr(support, "_parse_global_postgresql_restore_receipt", lambda value, **kwargs: parsed.append(kwargs))
    monkeypatch.setattr(caller, "git", lambda *_: b"same-blob")
    assert setup.auth.authenticate("restore", evidence, SHA) is True
    assert parsed[0] == {"run_id": "10", "attempt": "1", "support_sha": "f" * 40, "cleanup": False, "result_code": 0}
    monkeypatch.setattr(caller, "git", lambda *args: b"changed" if args[1].startswith(SHA) else b"old")
    with pytest.raises(caller.CallerError): setup.auth.authenticate("restore", evidence, SHA)


def test_pinned_imports_ignore_checkout_modules_and_restore_process_state():
    before = sys.modules["scripts"]
    root = Path(__file__).resolve().parents[1]
    reads = []
    def read(*args):
        assert args[:2] == ("cat-file", "blob") and args[2].startswith(SHA + ":scripts/")
        reads.append(args[2])
        return (root / args[2].split(":", 1)[1]).read_bytes()
    with caller.pinned_scripts(SHA, read):
        module = importlib.import_module("scripts.global_postgresql_publication_state")
        assert hasattr(module, "load_prepared_publication")
        assert sys.modules["scripts"] is not before
        with pytest.raises(caller.CallerError): importlib.import_module("scripts.unapproved")
    assert sys.modules["scripts"] is before and len(reads) == len(caller.MODULES)


@pytest.mark.parametrize("kind", ["rerun", "duplicate", "path", "excessive", "token_newline"])
def test_request_rejects_unbounded_or_unapproved_selectors(kind):
    value = request()
    if kind == "rerun": value["attempt"] = 2
    if kind == "path": value["candidate"] = "../other"
    if kind == "token_newline": value["token"] += "\n"
    raw = json.dumps(value).encode()
    if kind == "duplicate": raw = raw[:-1] + b',"sha":"other"}'
    if kind == "excessive": raw = b" " * 32769
    with pytest.raises((caller.CallerError, ValueError)): caller.parse_request(raw)


def test_transport_is_private_json_stdin_and_cannot_insert_shell_lines(tmp_path):
    value = request(); value["token"] = "synthetic-$(echo-secret)-'PYP_B1_REQUEST'"
    env = {"GITHUB_SHA": SHA, "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_TOKEN": value["token"],
           "B1_CANDIDATE": value["candidate"], "B1_PROGRAM": value["program"]}
    destination = tmp_path / "request.json"
    renderer.render(destination, env)
    text = destination.read_text(encoding="utf-8")
    assert json.loads(text) == value and len(text.splitlines()) == 1
    with pytest.raises(FileExistsError): renderer.render(destination, env)
    if sys.platform == "linux":
        assert destination.stat().st_mode & 0o777 == 0o600
        assert not text.startswith("#!/")


def test_workflow_keeps_dispatch_review_and_stdin_boundaries():
    root = Path(__file__).resolve().parents[1]
    text = (root / caller.WORKFLOW).read_text(encoding="utf-8")
    assert "environment: production" in text and "cancel-in-progress: false" in text
    assert "github.run_attempt == 1" in text and "inputs.preflight_only && 'preflight' || 'apply'" in text
    assert "preflight_only:" in text and "default: true" in text
    assert text.count("B1_PREFLIGHT_ONLY: ${{ inputs.preflight_only }}") == 2
    assert 'python -m scripts.render_global_postgresql_publication_request' in text
    assert '< "$b1_temp/request.json"' in text
    assert "workflow_run:" not in text and "pull_request:" not in text


def test_compatibility_workflow_and_renderer_use_only_compatibility_selector(tmp_path):
    root = Path(__file__).resolve().parents[1]
    workflow = (root / caller.COMPATIBILITY_WORKFLOW).read_text(encoding="utf-8")
    assert "b1-facial-schema-compatibility:" in workflow and "environment: production" in workflow
    assert "run-name: B1 compatibility" in workflow and "github.run_attempt == 1" in workflow
    env = {"GITHUB_SHA": SHA, "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_TOKEN": TOKEN,
           "B1_COMPATIBILITY": "d" * 64}
    destination = tmp_path / "compatibility.sh"
    renderer.render(destination, env)
    value = json.loads(destination.read_text(encoding="utf-8"))
    assert value["compatibility"] == "d" * 64 and "program" not in value and "candidate" not in value


def test_bundle_review_cannot_replace_host_operation_review(approved):
    approved.responses["/actions/runs/7/approvals"] = approved.bundle_review
    with pytest.raises(caller.CallerError):
        approved.auth.validate()


@pytest.mark.parametrize('kind', ['valid', 'empty', 'duplicate', 'sha', 'run', 'cleanup', 'proof', 'wrong_marker'])
def test_workflow_requires_complete_real_compatibility_receipt(kind):
    roles = ('face-search-worker', 'face-index-worker', 'face-maintenance-worker')
    env = {'GITHUB_SHA': SHA, 'GITHUB_RUN_ID': '7', 'GITHUB_RUN_ATTEMPT': '1', 'B1_COMPATIBILITY': 'd' * 64}
    value = {'status': 'validated', 'cleanup': 'verified', 'schema_head': '20261201_0133',
             'provenance': {'sha': SHA, 'run_id': 7, 'attempt': 1},
             'images': {role: 'sha256:' + 'b' * 64 for role in roles},
             'proofs': {role: {'schema_head': '20261201_0133', 'tables': 140, 'empty_claim': True} for role in roles}}
    if kind == 'sha': value['provenance']['sha'] = 'f' * 40
    if kind == 'run': value['provenance']['run_id'] = 8
    if kind == 'cleanup': value['cleanup'] = 'unverified'
    if kind == 'proof': value['proofs'][roles[0]]['empty_claim'] = False
    raw = 'b1_facial_compatibility_receipt=' + json.dumps(value) + '\n'
    if kind == 'empty': raw = ''
    if kind == 'duplicate': raw += raw
    if kind == 'wrong_marker': raw = raw.replace('b1_facial_compatibility_receipt=', 'b1_publication_receipt=')
    if kind == 'valid': assert renderer.verify_receipt(raw, env) == value
    else:
        with pytest.raises(ValueError): renderer.verify_receipt(raw, env)


def test_publication_receipt_and_explicit_remote_wrapper_contract():
    env = {'GITHUB_SHA': SHA, 'GITHUB_RUN_ID': '7', 'GITHUB_RUN_ATTEMPT': '1', 'B1_PROGRAM': 'd' * 64}
    value = {'phase': 'published_verified', 'sha': SHA, 'fingerprint': 'd' * 64}
    assert renderer.verify_receipt('b1_publication_receipt=' + json.dumps(value), env) == value
    value['fingerprint'] = 'e' * 64
    with pytest.raises(ValueError): renderer.verify_receipt('b1_publication_receipt=' + json.dumps(value), env)
    root = Path(__file__).resolve().parents[1]
    for path in (caller.WORKFLOW, caller.COMPATIBILITY_WORKFLOW):
        source = (root / path).read_text(encoding='utf-8')
        assert 'SSH_ORIGINAL_COMMAND=MARKINA_B1_TARGET_SHA=$GITHUB_SHA /usr/local/sbin/markina-gallery-preflight-ssh-wrapper' in source
        assert '--verify-receipt "$b1_temp/receipt.txt"' in source


@pytest.mark.skipif(sys.platform != "linux", reason="real POSIX forced-command boundary")
@pytest.mark.parametrize("kind", ["valid", "tampered_launcher", "arbitrary_command"])
def test_forced_b1_command_pins_source_and_leaves_stdin_as_data(tmp_path, kind):
    root = Path(__file__).resolve().parents[1]
    tools = tmp_path / "bin"; tools.mkdir()
    launcher = root / "scripts/launch_global_postgresql_publication.sh"
    payload = tmp_path / "launcher.sh"
    payload.write_text(launcher.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    if kind == "tampered_launcher":
        payload.write_text(payload.read_text() + "echo unreviewed\n")
    wrapper = tmp_path / "wrapper.sh"
    wrapper.write_text((root / "scripts/production-preflight-ssh-wrapper.sh").read_text(encoding="utf-8")
                       .replace("/opt/markina-gallery", str(tmp_path)), encoding="utf-8", newline="\n")

    def executable(name, body):
        path = tools / name
        path.write_text("#!" + sys.executable + "\n" + body, encoding="utf-8")
        path.chmod(0o700)

    executable("curl", "import sys,pathlib\nsys.stdout.buffer.write(pathlib.Path(" + repr(str(payload)) + ").read_bytes())\n")
    executable("git", "import sys,hashlib\nb=sys.stdin.buffer.read();print(hashlib.sha1(b'blob '+str(len(b)).encode()+b'\\0'+b).hexdigest())\n")
    executable("bash", "import sys,json\nprint(json.dumps({'argv':sys.argv[1:],'data':json.load(sys.stdin)}))\n")
    value = request(); value["token"] = "synthetic-$(touch-should-never-execute)"
    env = {**os.environ, "PATH": str(tools) + os.pathsep + os.environ["PATH"],
           "SSH_ORIGINAL_COMMAND": "MARKINA_B1_TARGET_SHA=" + SHA if kind != "arbitrary_command" else "bash -s"}
    result = subprocess.run(["/bin/bash", str(wrapper)], env=env, input=json.dumps(value),
                            capture_output=True, text=True, timeout=15, check=False)
    if kind != "valid":
        assert result.returncode != 0
        assert ("script diverge" if kind == "tampered_launcher" else "comando SSH") in result.stderr
        assert value["token"] not in result.stdout + result.stderr
        return
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["data"] == value and observed["argv"][0] == "-c"
    assert observed["argv"][1] == launcher.read_text(encoding="utf-8").rstrip("\n")
    assert observed["argv"][2:4] == ["--", SHA]
    source = (root / "scripts/global_postgresql_publication_caller.py").read_bytes().replace(b"\r\n", b"\n")
    assert observed["argv"][4] == hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
    assert value["token"] not in json.dumps(observed["argv"])

def test_preflight_review_cannot_authorize_mutating_operations(approved):
    setup = approved
    setup.auth._request['preflight'] = True
    setup.run['display_title'] = setup.run['display_title'].replace('B1 apply ', 'B1 preflight ')
    setup.auth.validate()
    executor = SimpleNamespace(_program=SimpleNamespace(fingerprint='c' * 64, payload={'sha': SHA, 'run_id': 9}),
        _maintenance=SimpleNamespace(fingerprint='d' * 64), _drain=SimpleNamespace(fingerprint='e' * 64))
    setup.responses['/actions/runs/9'] = dict(setup.run, path='.github/workflows/global-postgresql-backup-release.yml',
                                            status='completed', conclusion='success')
    setup.responses['/actions/runs/9/approvals'] = setup.bundle_review
    setup.auth.bind(executor)
    assert setup.auth.authorize('preflight-publication', SHA, 'c' * 64) is True
    for operation in ('execute-publication', 'apply-schema', 'apply', 'quiesce', 'publish-services', 'reopen-publication'):
        with pytest.raises(caller.CallerError):
            setup.auth.authorize(operation, SHA, 'c' * 64)


@pytest.mark.parametrize('value', [False, 'true', 1, None])
def test_preflight_selector_requires_exact_true(value):
    with pytest.raises(caller.CallerError):
        caller.parse_request(json.dumps(request() | {'preflight': value}).encode())


def test_preflight_transport_receipt_is_not_a_publication_receipt(tmp_path):
    env = {'GITHUB_SHA': SHA, 'GITHUB_RUN_ID': '7', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_TOKEN': TOKEN,
           'B1_PROGRAM': 'c' * 64, 'B1_CANDIDATE': 'b' * 64, 'B1_PREFLIGHT_ONLY': 'true'}
    target = tmp_path / 'preflight.json'
    renderer.render(target, env)
    assert json.loads(target.read_text()) == request() | {'preflight': True}
    value = {'phase': 'preflight_verified', 'sha': SHA, 'fingerprint': 'c' * 64, 'read_only': True,
             'provenance': {'sha': SHA, 'run_id': 7, 'attempt': 1}}
    raw = 'b1_publication_preflight_receipt=' + json.dumps(value)
    assert renderer.verify_receipt(raw, env) == value
    with pytest.raises(ValueError): renderer.verify_receipt(raw, env | {'B1_PREFLIGHT_ONLY': 'false'})
    with pytest.raises(ValueError):
        renderer.verify_receipt('b1_publication_receipt=' + json.dumps(value | {'phase': 'published_verified'}), env)
    value['read_only'] = False
    with pytest.raises(ValueError): renderer.verify_receipt('b1_publication_preflight_receipt=' + json.dumps(value), env)


def test_refusal_diagnostic_excludes_messages_urls_locals_and_credentials():
    from urllib.error import HTTPError
    try:
        try:
            caller.parse_request(b'{}')
        except caller.CallerError as inner:
            raise HTTPError('https://private.invalid/' + TOKEN, 403, TOKEN, {'Authorization': TOKEN}, None) from inner
    except HTTPError as error:
        result = caller.refusal_diagnostic(error)
    serialized = json.dumps(result)
    assert TOKEN not in serialized and 'private.invalid' not in serialized and 'Authorization' not in serialized
    assert result['chain'][0]['type'] == 'HTTPError' and result['chain'][0]['http_status'] == 403
    assert result['chain'][1]['type'] == 'CallerError'
    assert any(frame['function'] == 'parse_request' for frame in result['chain'][1]['frames'])

@pytest.mark.parametrize('wrapped', [False, True])
def test_transient_api_read_repeats_identical_read_only_and_sanitizes_logs(monkeypatch, capsys, wrapped):
    from urllib.error import HTTPError

    from scripts.verify_main_ci_evidence import EvidenceError
    calls, pauses = [], []
    monkeypatch.setattr(caller.time, 'sleep', pauses.append)
    def read():
        calls.append('fixed-get')
        if len(calls) == 1:
            try:
                raise HTTPError('https://private.invalid/' + TOKEN, 502, TOKEN, None, None)
            except HTTPError:
                if wrapped: raise EvidenceError('consulta_api_falhou') from None
                raise
        return {'verified': True}
    assert caller.retry_api_read(read) == {'verified': True}
    assert calls == ['fixed-get', 'fixed-get'] and pauses == [1]
    output = capsys.readouterr()
    assert output.out == '' and TOKEN not in output.err and 'private.invalid' not in output.err
    assert '"http_status": 502' in output.err


@pytest.mark.parametrize('code', [301, 401, 403, 404, 429])
def test_permanent_http_failure_is_not_repeated(monkeypatch, code):
    from urllib.error import HTTPError
    calls = []
    monkeypatch.setattr(caller.time, 'sleep', lambda _: pytest.fail('permanent gate must not wait/retry'))
    def read():
        calls.append('get')
        raise HTTPError('https://private.invalid', code, TOKEN, None, None)
    with pytest.raises(HTTPError): caller.retry_api_read(read)
    assert calls == ['get']


def test_api_read_retry_exhaustion_stays_closed(monkeypatch):
    from urllib.error import HTTPError
    calls, pauses = [], []
    monkeypatch.setattr(caller.time, 'sleep', pauses.append)
    def read():
        calls.append('get')
        raise HTTPError('https://private.invalid', 503, TOKEN, None, None)
    with pytest.raises(HTTPError): caller.retry_api_read(read)
    assert calls == ['get'] * 3 and pauses == [1, 2]


@pytest.mark.parametrize('kind', ['invalid_evidence', 'tls', 'invalid_json'])
def test_nonnetwork_gate_failure_is_not_repeated(monkeypatch, kind):
    from ssl import SSLCertVerificationError
    from urllib.error import URLError

    from scripts.verify_main_ci_evidence import EvidenceError
    calls = []
    def read():
        calls.append('get')
        if kind == 'tls': raise URLError(SSLCertVerificationError(TOKEN))
        if kind == 'invalid_json': raise ValueError(TOKEN)
        raise EvidenceError('ci_obrigatorio_ausente')
    monkeypatch.setattr(caller.time, 'sleep', lambda _: pytest.fail('invalid evidence must not retry'))
    with pytest.raises((EvidenceError, URLError, ValueError)): caller.retry_api_read(read)
    assert calls == ['get']


@pytest.mark.parametrize("fault", [None, "title", "review", "migration"])
def test_expansion_authenticates_failed_apply_and_preserves_migration_tree(approved, monkeypatch, fault):
    setup = approved
    setup.auth.validate()
    prior = "a" * 39 + "9"
    source = {"sha": prior, "candidate": "e" * 64, "program": "f" * 64, "run_id": 8, "backup_digest": "0" * 64}
    setup.responses["/actions/runs/8"] = dict(setup.run, head_sha=prior, status="completed", conclusion="failure",
        display_title=f"B1 apply {prior} {source['candidate']} {source['program']}")
    setup.responses["/actions/runs/8/approvals"] = deepcopy(setup.review)
    if fault == "title": setup.responses["/actions/runs/8"]["display_title"] += " altered"
    if fault == "review": setup.responses["/actions/runs/8/approvals"][0]["state"] = "rejected"

    def git(*args):
        if args[0] == "merge-base":
            assert args == ("merge-base", "--is-ancestor", prior, SHA)
            return b""
        return b"changed" if fault == "migration" and args[1] == SHA + ":backend/migrations" else b"pinned"

    monkeypatch.setattr(caller, "git", git)
    if fault is None:
        assert setup.auth.authenticate("expansion", source, SHA) is True
        assert setup.auth._authenticated_expansion_sha == SHA
    else:
        with pytest.raises(caller.CallerError):
            setup.auth.authenticate("expansion", source, SHA)
        assert not hasattr(setup.auth, "_authenticated_expansion_sha")


def test_expanded_program_authorization_excludes_apply_schema(approved):
    setup = approved
    setup.auth.validate()
    setup.responses["/actions/runs/9"] = dict(setup.run, path=".github/workflows/global-postgresql-backup-release.yml",
                                            status="completed", conclusion="success")
    setup.responses["/actions/runs/9/approvals"] = setup.bundle_review
    program = SimpleNamespace(fingerprint="c" * 64, payload={"sha": SHA, "run_id": 9, "expansion_source": {}})
    executor = SimpleNamespace(_program=program, _maintenance=SimpleNamespace(fingerprint="d" * 64),
                               _drain=SimpleNamespace(fingerprint="e" * 64))
    setup.auth.bind(executor)
    assert setup.auth.authorize("continue-expanded", SHA, "c" * 64) is True
    with pytest.raises(caller.CallerError):
        setup.auth.authorize("apply-schema", SHA, "c" * 64)



def test_refusal_diagnostic_reaches_inner_drain_failure_without_exception_text():
    from scripts.global_postgresql_host_observation import ObservationError

    origin = ObservationError(TOKEN)
    nested = origin
    for _ in range(8):
        wrapper = ValueError(TOKEN)
        wrapper.__cause__ = nested
        nested = wrapper
    chain = caller.refusal_diagnostic(nested)["chain"]
    assert len(chain) == 9 and chain[-1]["type"] == "ObservationError"
    assert TOKEN not in json.dumps(chain)


@pytest.mark.parametrize("fault", [None, "normal", "other_pin", "other_dependency", "dockerfile", "lock", "backup", "smoke"])
def test_historical_tools_allow_only_exact_http_delta(monkeypatch, fault):
    before = b"fastapi>=0.115\nuvicorn[standard]>=0.30\n"
    after = (b"fastapi==0.165.1\n"
             b"# Compatibilidade HTTP comprovada; API1.46 altera assinatura de get_logger.\n"
             b"opentelemetry-api==1.44.0\nuvicorn[standard]>=0.30\n")
    if fault == "other_pin": after = after.replace(b"1.44.0", b"1.46.0")
    if fault == "other_dependency": after += b"redis==1.0\n"
    changed = {"dockerfile":"backend/Dockerfile", "lock":"backend/backup-tools.lock",
               "backup":"backend/app/global_postgresql_backup.py", "smoke":"scripts/smoke_backup_worker_tools.sh"}.get(fault)
    def git(*args):
        revision = args[-1]; target = revision.startswith("new:"); path = revision.split(":", 1)[1]
        if args[0] == "rev-parse":
            return b"new" if target and path in {"backend/requirements.txt", changed} else b"old"
        assert args[:2] == ("cat-file", "blob") and path == "backend/requirements.txt"
        return after if target else before
    monkeypatch.setattr(caller, "git", git)
    assert caller.same_historical_tools("old", "new", http_pins=fault != "normal") is (fault is None)
