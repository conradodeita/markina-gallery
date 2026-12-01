import sys
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import selective_postgresql_handoff as handoff
import send_selective_postgresql_receipt as sender

SHA = "a" * 40
CID = "b" * 64
IMAGE = "sha256:" + "c" * 64


def test_executor_passes_only_fixed_mounts_and_never_mounts_docker_socket(
    tmp_path, monkeypatch
):
    commands = []
    monkeypatch.setattr(handoff, "executor_names", lambda *_: set())
    monkeypatch.setattr(handoff, "private_file", lambda *_: None)
    monkeypatch.setattr(
        handoff, "cleanup_executors", lambda *args: commands.append(("cleanup", *args))
    )
    monkeypatch.setattr(
        handoff,
        "inspect",
        lambda *_: {
            "Id": CID,
            "Image": IMAGE,
            "HostConfig": {"NetworkMode": "container:" + "d" * 64},
        },
    )

    def docker(*args, **kwargs):
        commands.append(args)
        if args[0] == "run":
            return CID
        if args[1] == "wait":
            return "0"
        return '{"binding":"verified"}'

    monkeypatch.setattr(handoff, "docker", docker)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    result = handoff.run_executor(
        "preflight",
        runtime=runtime,
        image_id=IMAGE,
        db_id="d" * 64,
        operation_id=uuid4(),
        run_id="12",
        attempt="1",
        sha=SHA,
    )
    assert result == {"binding": "verified"}
    args = commands[0]
    assert args[args.index("--network") + 1] == "container:" + "d" * 64
    assert "HOME=/tmp" in args
    assert "--cap-add=DAC_OVERRIDE" not in args
    mounts = [args[i + 1] for i, value in enumerate(args) if value == "--mount"]
    assert all(value.endswith(",readonly") for value in mounts)
    assert not any("docker.sock" in value for value in mounts)
    assert not any(
        value
        == "type=bind,source=/etc/pyp-global-postgresql-backup,target=/etc/pyp-global-postgresql-backup,readonly"
        for value in mounts
    )
    assert all(
        secret not in " ".join(args) for secret in ["dsn-value", "access-token-value"]
    )
    assert commands[-1] == ("cleanup", "12", "1", SHA)


@pytest.mark.parametrize(
    "revision,target", [(SHA, "api-runtime"), ("d" * 40, "backup-worker")]
)
def test_cleanup_refuses_wrong_image_without_removing_resource(
    monkeypatch, revision, target
):
    name = "pyp-selective-exec-12-1-execute"
    monkeypatch.setattr(handoff, "executor_names", lambda *_: {name})
    labels = {
        "org.opencontainers.image.revision": revision,
        "com.markina-gallery.build-target": target,
    }
    record = {
        "Id": CID,
        "Name": "/" + name,
        "Image": IMAGE,
        "Config": {
            "Labels": labels
            | {f"{handoff.LABEL}.run": "12", f"{handoff.LABEL}.attempt": "1"}
        },
        "HostConfig": {
            "ReadonlyRootfs": True,
            "Privileged": False,
            "PortBindings": {},
            "NetworkMode": "container:" + "d" * 64,
            "CapDrop": ["ALL"],
        },
        "Mounts": [],
    }
    monkeypatch.setattr(
        handoff,
        "inspect",
        lambda kind, _: {"Config": {"Labels": labels}} if kind == "image" else record,
    )
    monkeypatch.setattr(
        handoff,
        "docker",
        lambda *_args, **_kw: pytest.fail("unverified cleanup removed a resource"),
    )
    with pytest.raises(
        handoff.HandoffError, match="selective_executor_cleanup_unverified"
    ):
        handoff.cleanup_executors("12", "1", SHA)


@pytest.mark.parametrize("outcome", ["success", "failure", "cancelled"])
def test_sender_only_sends_to_fixed_callback_without_redirect_or_proxy(
    tmp_path, monkeypatch, outcome
):
    monkeypatch.setenv("SELECTIVE_EXECUTION_OUTCOME", outcome)
    monkeypatch.setenv("SELECTIVE_CLEANUP_OUTCOME", "success")
    receipt = b'{"fixture":"sanitized"}'
    (tmp_path / "pyp-selective-receipt.json").write_bytes(receipt)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv(
        "ACTIONS_ID_TOKEN_REQUEST_URL",
        "https://token.actions.githubusercontent.com/request?audience=wrong",
    )
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "synthetic-request-token")
    calls = []

    class Response:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self, limit):
            assert limit == 32769
            return b'{"value":"synthetic-oidc-token"}'

    class Opener:
        def open(self, request, *, timeout):
            calls.append(request)
            assert timeout == 20
            return Response()

    def build(*handlers):
        assert handlers[0].proxies == {}
        assert handlers[1] is sender.NoRedirect
        return Opener()

    monkeypatch.setattr(sender.urllib.request, "build_opener", build)
    assert sender.main() == 0
    assert len(calls) == 2
    assert "tenant-postgresql-recovery" in calls[0].full_url
    assert calls[1].full_url == sender.CALLBACK
    assert calls[1].data == (
        receipt if outcome == "success" else b'{"outcome":"unknown"}'
    )
    assert calls[1].get_header("Authorization") == "Bearer synthetic-oidc-token"


def test_sender_refuses_oversized_receipt_before_token_request(tmp_path, monkeypatch):
    (tmp_path / "pyp-selective-receipt.json").write_bytes(b"x" * 32769)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setattr(
        sender.urllib.request,
        "build_opener",
        lambda *_: pytest.fail("requested token for invalid body"),
    )
    assert sender.main() == 1


def test_workflow_has_protected_dispatch_cleanup_and_receipt_order():
    import yaml

    workflow = yaml.safe_load(
        Path(".github/workflows/production-tenant-postgresql-recovery.yml").read_text(
            encoding="utf-8"
        )
    )
    job = workflow["jobs"]["prepare-tenant-recovery"]
    assert job["environment"] == "production"
    assert job["permissions"]["id-token"] == "write"
    steps = job["steps"]
    execution = next(
        i for i, step in enumerate(steps) if step.get("id") == "selective_execution"
    )
    cleanup = next(
        i for i, step in enumerate(steps) if step.get("id") == "selective_cleanup"
    )
    receipt = next(
        i
        for i, step in enumerate(steps)
        if "send_selective_postgresql_receipt.py" in step.get("run", "")
    )
    assert execution < cleanup < receipt
    assert "always()" in steps[cleanup]["if"]
    assert "always()" in steps[receipt]["if"]
    assert (
        steps[receipt]["env"]["SELECTIVE_CLEANUP_OUTCOME"]
        == "${{ steps.selective_cleanup.outcome }}"
    )
    assert steps[-1]["if"] == "${{ always() }}"


def test_ssh_handoff_validates_inputs_and_cleans_temporary_keys(tmp_path, monkeypatch):
    import os
    import shutil
    import subprocess

    script = Path("scripts/run-selective-postgresql-handoff.sh").resolve()
    fake = tmp_path / "ssh"
    fake.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$@" > "$SSH_CAPTURE"\n'
        'cat > "$SSH_STDIN_CAPTURE"\n'
        'printf \'{"fixture":"receipt"}\\n\'\n',
        encoding="utf-8",
    )
    archive = tmp_path / "pyp-selective-runtime.tar"
    archive.write_bytes(b"fixture archive")
    env = os.environ | {
        "PATH": os.environ["PATH"],
        "FAKE_SSH": str(fake).replace("\\", "/"),
        "RUNNER_TEMP": str(tmp_path).replace("\\", "/"),
        "SSH_HOST": "fixture.example.test",
        "SSH_PORT": "22",
        "SSH_USER": "ubuntu",
        "SSH_KEY": "synthetic-private-key",
        "SSH_KNOWN_HOSTS": "synthetic-known-hosts",
        "GITHUB_REPOSITORY": "conradodeita/markina-gallery",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_SHA": SHA,
        "GITHUB_RUN_ID": "12",
        "GITHUB_RUN_ATTEMPT": "1",
        "OPERATION_ID": "7fc402e2-de81-49ce-a20d-8524c054d4e6",
        "SSH_CAPTURE": str(tmp_path / "ssh-call").replace("\\", "/"),
        "SSH_STDIN_CAPTURE": str(tmp_path / "ssh-input").replace("\\", "/"),
    }
    bash = (
        r"C:\Program Files\Git\bin\bash.exe"
        if os.name == "nt"
        else shutil.which("bash")
    )
    assert bash
    shell = 'ssh() { bash "$FAKE_SSH" "$@"; }; export -f ssh; bash "$1" "$2"'
    invalid = subprocess.run(
        [bash, "-c", shell, "fixture", str(script), "execute"],
        env=env | {"OPERATION_ID": "'; arbitrary-command"},
        capture_output=True,
        check=False,
    )
    assert invalid.returncode != 0
    assert not (tmp_path / "ssh-call").exists()
    result = subprocess.run(
        [bash, "-c", shell, "fixture", str(script), "execute"],
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    command = (tmp_path / "ssh-call").read_text(encoding="utf-8")
    assert "StrictHostKeyChecking=yes" in command
    assert "--sha '" + SHA + "'" in command
    assert "selective_postgresql_handoff.py" in command
    assert (tmp_path / "ssh-input").read_bytes() == b"fixture archive"
    assert "synthetic-private-key" not in command
    assert not list(tmp_path.glob("pyp-selective-key.*"))
    assert not list(tmp_path.glob("pyp-selective-hosts.*"))
