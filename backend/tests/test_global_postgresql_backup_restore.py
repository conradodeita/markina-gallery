from __future__ import annotations

import json
import os
import stat
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

import pytest
from scripts import restore_global_postgresql_backup as restore

from app import global_postgresql_backup as backup

RUN_ID = "123456789"
ATTEMPT = "1"
CONTAINER_ID = "a" * 64
IMAGE_ID = "sha256:" + "b" * 64
SNAPSHOT_ID = "c" * 64
SHA = "d" * 40
ARCHIVE_SHA256 = "e" * 64


def test_owned_container_discovery_requests_full_docker_ids() -> None:
    calls: list[list[str]] = []

    def docker_output(args: list[str]) -> str:
        calls.append(args)
        # Docker abbreviates container IDs unless explicitly asked otherwise.
        return CONTAINER_ID if "--no-trunc" in args else CONTAINER_ID[:12]

    with patch.object(restore, "_docker_text", side_effect=docker_output):
        assert restore._owned_container_ids(RUN_ID, ATTEMPT) == [CONTAINER_ID]
    assert calls == [[
        "container", "ls", "--all", "--quiet", "--no-trunc",
        "--filter", f"label={restore.RESTORE_LABEL_PREFIX}.run_id={RUN_ID}",
        "--filter", f"label={restore.RESTORE_LABEL_PREFIX}.attempt={ATTEMPT}",
    ]]


def _validated_snapshot() -> SimpleNamespace:
    return SimpleNamespace(
        snapshot_id=SNAPSHOT_ID,
        created_at=datetime(2026, 11, 29, 10, 0, tzinfo=restore.UTC),
        archive_size_bytes=8192,
        archive_sha256=ARCHIVE_SHA256,
    )


def _base_protected_receipt(status: str = "validated") -> dict[str, object]:
    return {
        "run_id": RUN_ID,
        "attempt": ATTEMPT,
        "sha": SHA,
        "status": status,
        "error_code": "",
        "snapshot_id": SNAPSHOT_ID,
        "snapshot_created_at_utc": "2026-11-29T10:00:00.000Z",
        "archive_sha256": ARCHIVE_SHA256,
        "archive_size_bytes": 8192,
        "target_identity": restore._restore_target_identity(RUN_ID, ATTEMPT),
        "started_at_utc": "2026-11-29T10:01:00.000Z",
        "completed_at_utc": "2026-11-29T10:01:05.000Z",
        "duration_ms": 5000,
        "postgres_version": "17.11",
        "schema_head": "20261128_0129",
        "cleanup": "verified",
    }


def _config(tmp_path: Path) -> backup.GlobalPostgreSQLBackupConfig:
    password = tmp_path / "password.fixture"
    rclone = tmp_path / "rclone.fixture"
    password.write_text("synthetic-only", encoding="utf-8")
    rclone.write_text("synthetic-only", encoding="utf-8")
    if os.name == "posix":
        password.chmod(0o600)
        rclone.chmod(0o600)
    return backup.GlobalPostgreSQLBackupConfig(
        repository="rclone:fixture:global-postgresql",
        restic_password_file=password,
        rclone_config_file=rclone,
        repository_root=tmp_path,
    )


def _mark_pinned_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(restore, "_PINNED_BACKUP_ENGINE_SHA", SHA)
    monkeypatch.setattr(restore, "_PINNED_BACKUP_TOOLS_LOCK", "synthetic-tools-lock\n")
    monkeypatch.setattr(restore.backup, "__pyp_source_sha__", SHA, raising=False)


def test_read_tool_lock_uses_the_pinned_blob_instead_of_checkout_file(monkeypatch, tmp_path: Path) -> None:
    lock_path = Path(__file__).resolve().parents[1] / "backup-tools.lock"
    pinned_text = lock_path.read_text(encoding="utf-8")
    monkeypatch.setattr(restore, "BACKEND", tmp_path)
    monkeypatch.setattr(restore, "_PINNED_BACKUP_TOOLS_LOCK", pinned_text)

    pins = restore._read_tool_lock()

    assert pins["RESTIC_VERSION"] == backup.PINNED_RESTIC_VERSION
    assert pins["RCLONE_VERSION"] == backup.PINNED_RCLONE_VERSION


def _environment(tmp_path: Path) -> dict[str, str]:
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir()
    summary = tmp_path / "step-summary.md"
    summary.write_text("", encoding="utf-8")
    return {
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_STEP_SUMMARY": str(summary),
        "GITHUB_RUN_ID": RUN_ID,
        "GITHUB_RUN_ATTEMPT": ATTEMPT,
        "GITHUB_SHA": SHA,
        "GLOBAL_POSTGRESQL_BACKUP_REPOSITORY": "rclone:fixture:global-postgresql",
        "GLOBAL_POSTGRESQL_BACKUP_RESTIC_PASSWORD_FILE": str(tmp_path / "password.fixture"),
        "GLOBAL_POSTGRESQL_BACKUP_RCLONE_CONFIG_FILE": str(tmp_path / "rclone.fixture"),
        "GLOBAL_POSTGRESQL_BACKUP_CODE_ROOT": str(tmp_path),
    }


def _inspection_output(
    *, network: str = "none", ports: str = "null", mounts: str = "[]", image: str = IMAGE_ID
) -> str:
    labels = {
        f"{restore.RESTORE_LABEL_PREFIX}.run_id": RUN_ID,
        f"{restore.RESTORE_LABEL_PREFIX}.attempt": ATTEMPT,
    }
    tmpfs = {"/var/lib/postgresql/data": restore.TEMPFS_SPEC.split(":", maxsplit=1)[1]}
    return "|".join(
        (image, network, ports, json.dumps(tmpfs), mounts, json.dumps(labels), "true")
    )


def test_execution_identity_accepts_only_workflow_ids() -> None:
    assert restore._execution_identity(RUN_ID, ATTEMPT) == (RUN_ID, ATTEMPT)
    for run_id, attempt in (("0", "1"), ("../1", "1"), (RUN_ID, "0"), (RUN_ID, "1/2")):
        with pytest.raises(restore.RestoreError, match="restore_execution_identity_invalid"):
            restore._execution_identity(run_id, attempt)


def test_docker_command_is_fixed_to_local_socket_and_excludes_app_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCKER_HOST", "tcp://remote.invalid:2376")
    monkeypatch.setenv("DOCKER_CONTEXT", "remote")
    monkeypatch.setenv("DATABASE_URL", "postgresql://active.invalid/application")
    monkeypatch.setenv("REDIS_URL", "redis://active.invalid/queue")

    assert restore._docker_command(["inspect", CONTAINER_ID]) == [
        "docker",
        "--host",
        "unix:///var/run/docker.sock",
        "inspect",
        CONTAINER_ID,
    ]
    environment = restore._docker_environment()
    assert environment.get("PATH")
    assert not {"DOCKER_HOST", "DOCKER_CONTEXT", "DATABASE_URL", "REDIS_URL"}.intersection(
        environment
    )


def test_docker_subprocess_uses_isolated_environment_and_local_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCKER_HOST", "tcp://remote.invalid:2376")
    monkeypatch.setenv("DOCKER_CONTEXT", "remote")
    monkeypatch.setenv("DATABASE_URL", "postgresql://active.invalid/application")
    monkeypatch.setenv("REDIS_URL", "redis://active.invalid/queue")
    completed = SimpleNamespace(returncode=0, stdout=b"synthetic")

    with patch.object(restore.subprocess, "run", return_value=completed) as run:
        result = restore._docker(["container", "inspect", CONTAINER_ID])

    args, kwargs = run.call_args
    assert args[0] == [
        "docker",
        "--host",
        "unix:///var/run/docker.sock",
        "container",
        "inspect",
        CONTAINER_ID,
    ]
    assert kwargs["env"].get("PATH")
    assert not {"DOCKER_HOST", "DOCKER_CONTEXT", "DATABASE_URL", "REDIS_URL"}.intersection(
        kwargs["env"]
    )
    assert result.stdout == b"synthetic"


def test_wait_for_postgres_prefixes_local_docker_host_once() -> None:
    results = (
        SimpleNamespace(returncode=0, stdout=b""),
        SimpleNamespace(returncode=0, stdout=b"PostgreSQL 17.11.0\n"),
    )
    with patch.object(restore.subprocess, "run", side_effect=results) as run:
        assert restore._wait_for_postgres(CONTAINER_ID) == "17.11.0"

    expected = [
        restore._docker_command(
            ["exec", CONTAINER_ID, "pg_isready", "-h", "/var/run/postgresql", "-U", "postgres"]
        ),
        restore._docker_command(["exec", CONTAINER_ID, "postgres", "--version"]),
    ]
    observed = [call.args[0] for call in run.call_args_list]
    assert observed == expected
    assert all(command.count("--host") == 1 for command in observed)


def test_temp_workspace_cleanup_removes_only_marked_execution(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    target = restore._temp_workspace(environment, RUN_ID, ATTEMPT)
    tools = target / restore.TEMP_TOOL_DIR
    tools.mkdir()
    (tools / "synthetic-tool").write_bytes(b"test")

    restore._cleanup_temp_workspace(environment, RUN_ID, ATTEMPT)

    assert not target.exists()


def test_temp_workspace_removes_own_partial_directory_when_marker_write_fails(
    tmp_path: Path,
) -> None:
    environment = _environment(tmp_path)
    target = Path(environment["RUNNER_TEMP"]) / f"{restore.TEMP_PREFIX}-{RUN_ID}-{ATTEMPT}"

    with (
        patch.object(restore.os, "fdopen", side_effect=OSError("synthetic write failure")),
        pytest.raises(restore.RestoreError, match="restore_temp_unavailable"),
    ):
        restore._temp_workspace(environment, RUN_ID, ATTEMPT)

    assert not target.exists()


def test_temp_workspace_cleanup_fails_closed_on_unowned_contents(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    target = restore._temp_workspace(environment, RUN_ID, ATTEMPT)
    unexpected = target / "unexpected.fixture"
    unexpected.write_text("preserve", encoding="utf-8")

    with pytest.raises(restore.RestoreError, match="restore_cleanup_unverified"):
        restore._cleanup_temp_workspace(environment, RUN_ID, ATTEMPT)

    assert unexpected.read_text(encoding="utf-8") == "preserve"
    assert target.exists()


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("unexpected.fixture", "preserve"),
        (restore.TEMP_MARKER, "run=other\nattempt=other\n"),
    ],
)
def test_partial_temp_workspace_cleanup_preserves_unidentified_content(
    tmp_path: Path, name: str, content: str
) -> None:
    environment = _environment(tmp_path)
    root = Path(environment["RUNNER_TEMP"]).resolve()
    target = root / f"{restore.TEMP_PREFIX}-{RUN_ID}-{ATTEMPT}"
    target.mkdir(mode=0o700)
    entry = target / name
    entry.write_text(content, encoding="ascii")

    with pytest.raises(restore.RestoreError, match="restore_cleanup_unverified"):
        restore._cleanup_partial_temp_workspace(root, target, RUN_ID, ATTEMPT)

    assert target.is_dir()
    assert entry.read_text(encoding="ascii") == content


@pytest.mark.parametrize(
    ("network", "ports", "mounts", "image"),
    [
        ("bridge", "null", "[]", IMAGE_ID),
        ("none", '{"5432/tcp":[{"HostPort":"15432"}]}', "[]", IMAGE_ID),
        ("none", "null", '[{"Type":"bind"}]', IMAGE_ID),
        ("none", "null", "[]", "sha256:" + "e" * 64),
    ],
)
def test_isolated_container_verification_rejects_network_ports_mounts_or_wrong_image(
    network: str, ports: str, mounts: str, image: str
) -> None:
    with (
        patch.object(
            restore,
            "_docker_text",
            return_value=_inspection_output(network=network, ports=ports, mounts=mounts, image=image),
        ),
        pytest.raises(restore.RestoreError, match="restore_container_isolation_unverified"),
    ):
        restore._verify_isolated_container(CONTAINER_ID, RUN_ID, ATTEMPT, IMAGE_ID)


def test_isolated_container_verification_accepts_exact_synthetic_envelope() -> None:
    with patch.object(restore, "_docker_text", return_value=_inspection_output()):
        restore._verify_isolated_container(CONTAINER_ID, RUN_ID, ATTEMPT, IMAGE_ID)


def test_container_create_uses_only_private_network_tmpfs_and_owned_labels() -> None:
    result = SimpleNamespace(stdout=CONTAINER_ID.encode("ascii"))
    with (
        patch.object(restore, "_owned_container_ids", side_effect=([], [CONTAINER_ID])),
        patch.object(restore, "_docker", return_value=result) as docker,
        patch.object(restore, "_verify_isolated_container") as verify,
    ):
        created = restore._create_isolated_postgres(RUN_ID, ATTEMPT, IMAGE_ID)

    command = docker.call_args.args[0]
    assert created == CONTAINER_ID
    assert command[0] == "run"
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--tmpfs") + 1] == restore.TEMPFS_SPEC
    assert "--name" in command
    assert "--label" in command
    assert not {"-p", "--publish", "-v", "--volume"}.intersection(command)
    assert command[-6:] == [
        restore.POSTGRES_IMAGE,
        "postgres",
        "-c",
        "listen_addresses=",
        "-c",
        "unix_socket_directories=/var/run/postgresql",
    ]
    verify.assert_called_once_with(CONTAINER_ID, RUN_ID, ATTEMPT, IMAGE_ID)


def test_container_cleanup_requires_identity_and_confirms_absence() -> None:
    with (
        patch.object(restore, "_owned_container_ids", side_effect=([CONTAINER_ID], [])),
        patch.object(restore, "_verify_container_identity_for_cleanup") as verify,
        patch.object(restore, "_docker") as docker,
    ):
        restore._cleanup_owned_container(RUN_ID, ATTEMPT)

    verify.assert_called_once_with(CONTAINER_ID, RUN_ID, ATTEMPT)
    docker.assert_called_once_with(["container", "rm", "--force", "--volumes", CONTAINER_ID])


@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_error"),
    [
        (None, "validated", ""),
        ("restore_archive_failed", "failed", "restore_archive_failed"),
        ("restore_interrupted", "unknown", "restore_interrupted"),
    ],
)
def test_execute_always_cleans_temp_target_and_writes_sanitized_summary(
    tmp_path: Path, failure: str | None, expected_status: str, expected_error: str
) -> None:
    environment = _environment(tmp_path)
    config = _config(tmp_path)

    def stream(**_kwargs: object) -> None:
        if failure is not None:
            raise restore.RestoreError(failure)

    with (
        patch.object(restore, "_load_config", return_value=config),
        patch.object(backup, "_validate_config"),
        patch.object(restore, "_install_restore_tools", return_value=(Path("restic"), Path("rclone"))),
        patch.object(restore, "_ensure_postgres_image", return_value=IMAGE_ID),
        patch.object(
            restore, "_create_isolated_postgres", return_value=CONTAINER_ID
        ) as create_target,
        patch.object(restore, "_wait_for_postgres", return_value="17.11.0"),
        patch.object(
            backup,
            "resolve_latest_validated_global_postgresql_snapshot",
            return_value=_validated_snapshot(),
        ),
        patch.object(backup, "_command_environment", return_value=(None, {})),
        patch.object(restore, "_stream_archive_to_postgres", side_effect=stream) as restore_archive,
        patch.object(
            restore, "_read_restored_metadata", return_value=("17.11", "20261128_0129")
        ) as read_metadata,
        patch.object(restore, "_cleanup_owned_container") as cleanup_container,
    ):
        status = restore.execute_isolated_restore(environment)

    assert status == (0 if expected_status == "validated" else 1)
    create_target.assert_called_once_with(RUN_ID, ATTEMPT, IMAGE_ID)
    restore_archive.assert_called_once()
    assert restore_archive.call_args.kwargs["container_id"] == CONTAINER_ID
    if failure is None:
        read_metadata.assert_called_once_with(CONTAINER_ID)
    else:
        read_metadata.assert_not_called()
    cleanup_container.assert_called_once_with(RUN_ID, ATTEMPT)
    assert not (Path(environment["RUNNER_TEMP"]) / f"{restore.TEMP_PREFIX}-{RUN_ID}-{ATTEMPT}").exists()
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert f"`{expected_status}`" in summary
    assert f"`{SNAPSHOT_ID}`" in summary
    if expected_error:
        assert expected_error in summary
    else:
        assert "Código sanitizado" not in summary
    assert str(tmp_path) not in summary
    assert "synthetic-only" not in summary


def test_execute_marks_result_unknown_when_cleanup_cannot_be_verified(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    config = _config(tmp_path)
    with (
        patch.object(restore, "_load_config", return_value=config),
        patch.object(backup, "_validate_config"),
        patch.object(restore, "_install_restore_tools", return_value=(Path("restic"), Path("rclone"))),
        patch.object(restore, "_ensure_postgres_image", return_value=IMAGE_ID),
        patch.object(restore, "_create_isolated_postgres", return_value=CONTAINER_ID),
        patch.object(restore, "_wait_for_postgres", return_value="17.11.0"),
        patch.object(
            backup,
            "resolve_latest_validated_global_postgresql_snapshot",
            return_value=_validated_snapshot(),
        ),
        patch.object(backup, "_command_environment", return_value=(None, {})),
        patch.object(restore, "_stream_archive_to_postgres"),
        patch.object(restore, "_read_restored_metadata", return_value=("17.11", "20261128_0129")),
        patch.object(
            restore,
            "_cleanup_owned_container",
            side_effect=restore.RestoreError("restore_cleanup_unverified"),
        ),
    ):
        status = restore.execute_isolated_restore(environment)

    assert status == 1
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert "`unknown`" in summary
    assert "`unverified`" in summary
    assert "restore_cleanup_unverified" in summary


def test_execute_sigterm_runs_finally_cleanup_and_records_unknown(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    config = _config(tmp_path)
    installed_handlers: dict[int, object] = {}

    def register_signal(signum: int, handler: object) -> object:
        if callable(handler):
            installed_handlers[signum] = handler
        return restore.signal.SIG_DFL

    def interrupt_restore(**_kwargs: object) -> None:
        handler = installed_handlers[restore.signal.SIGTERM]
        assert callable(handler)
        handler(restore.signal.SIGTERM, None)

    with (
        patch.object(restore.signal, "signal", side_effect=register_signal),
        patch.object(restore, "_load_config", return_value=config),
        patch.object(backup, "_validate_config"),
        patch.object(restore, "_install_restore_tools", return_value=(Path("restic"), Path("rclone"))),
        patch.object(restore, "_ensure_postgres_image", return_value=IMAGE_ID),
        patch.object(restore, "_create_isolated_postgres", return_value=CONTAINER_ID),
        patch.object(restore, "_wait_for_postgres", return_value="17.11.0"),
        patch.object(
            backup,
            "resolve_latest_validated_global_postgresql_snapshot",
            return_value=_validated_snapshot(),
        ),
        patch.object(backup, "_command_environment", return_value=(None, {})),
        patch.object(restore, "_stream_archive_to_postgres", side_effect=interrupt_restore),
        patch.object(restore, "_read_restored_metadata", return_value=("17.11", "20261128_0129")),
        patch.object(restore, "_cleanup_owned_container") as cleanup_container,
    ):
        status = restore.execute_isolated_restore(environment)

    assert status == 1
    cleanup_container.assert_called_once_with(RUN_ID, ATTEMPT)
    assert not (Path(environment["RUNNER_TEMP"]) / f"{restore.TEMP_PREFIX}-{RUN_ID}-{ATTEMPT}").exists()
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert "`unknown`" in summary
    assert "restore_interrupted" in summary
    assert "- Cleanup: `verified`" in summary
    assert str(tmp_path) not in summary


def test_execute_sigterm_during_workspace_creation_removes_unmarked_directory(
    tmp_path: Path,
) -> None:
    environment = _environment(tmp_path)
    target = Path(environment["RUNNER_TEMP"]) / f"{restore.TEMP_PREFIX}-{RUN_ID}-{ATTEMPT}"
    installed_handlers: dict[int, object] = {}
    real_os_open = restore.os.open

    def register_signal(signum: int, handler: object) -> object:
        if callable(handler):
            installed_handlers[signum] = handler
        return restore.signal.SIG_DFL

    def interrupt_before_marker(path: object, flags: int, mode: int = 0o777) -> int:
        if Path(path).name == restore.TEMP_MARKER:
            handler = installed_handlers[restore.signal.SIGTERM]
            assert callable(handler)
            handler(restore.signal.SIGTERM, None)
        return real_os_open(path, flags, mode)

    with (
        patch.object(restore.signal, "signal", side_effect=register_signal),
        patch.object(restore.os, "open", side_effect=interrupt_before_marker),
        patch.object(restore, "_load_config") as load_config,
        patch.object(restore, "_cleanup_owned_container") as cleanup_container,
    ):
        status = restore.execute_isolated_restore(environment)

    assert status == 1
    load_config.assert_not_called()
    cleanup_container.assert_called_once_with(RUN_ID, ATTEMPT)
    assert not target.exists()
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert "`unknown`" in summary
    assert "restore_interrupted" in summary
    assert "- Cleanup: `verified`" in summary
    assert str(tmp_path) not in summary


def test_cleanup_operation_is_idempotent_and_keeps_one_sanitized_line(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    with (
        patch.object(restore, "_cleanup_owned_container") as cleanup_container,
        patch.object(restore, "_cleanup_temp_workspace") as cleanup_workspace,
    ):
        assert restore.cleanup_isolated_restore(environment) == 0
        assert restore.cleanup_isolated_restore(environment) == 0

    assert cleanup_container.call_args_list == [call(RUN_ID, ATTEMPT), call(RUN_ID, ATTEMPT)]
    assert cleanup_workspace.call_args_list == [
        call(environment, RUN_ID, ATTEMPT),
        call(environment, RUN_ID, ATTEMPT),
    ]
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert summary.count("- Cleanup final da restauração isolada: `verified`") == 1


def test_cleanup_removes_actual_synthetic_resources_idempotently(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    workspace = restore._temp_workspace(environment, RUN_ID, ATTEMPT)
    tools = workspace / restore.TEMP_TOOL_DIR
    tools.mkdir()
    (tools / "synthetic-tool").write_bytes(b"synthetic-only")
    container = {"exists": True, "inspect_calls": 0, "remove_calls": 0, "list_calls": 0}
    expected_labels = {
        f"{restore.RESTORE_LABEL_PREFIX}.run_id": RUN_ID,
        f"{restore.RESTORE_LABEL_PREFIX}.attempt": ATTEMPT,
    }
    expected_tmpfs = {
        "/var/lib/postgresql/data": restore.TEMPFS_SPEC.split(":", maxsplit=1)[1],
    }

    def docker_text(args: list[str], *, timeout: int = 60) -> str:
        del timeout
        if args[:4] == ["container", "ls", "--all", "--quiet"]:
            container["list_calls"] += 1
            assert args[4:] == ["--no-trunc", *restore._label_filters(RUN_ID, ATTEMPT)]
            return CONTAINER_ID if container["exists"] else ""
        if args[:2] == ["inspect", "--format"]:
            assert args[-1] == CONTAINER_ID
            container["inspect_calls"] += 1
            return "|".join((
                f"/pyp-global-pg-restore-{RUN_ID}-{ATTEMPT}",
                restore.POSTGRES_IMAGE,
                "none",
                "<nil>",
                json.dumps(expected_tmpfs),
                "[]",
                json.dumps(expected_labels),
            ))
        raise AssertionError("unexpected synthetic Docker inspection")

    def docker(args: list[str], *, timeout: int = 60) -> SimpleNamespace:
        del timeout
        assert args == ["container", "rm", "--force", "--volumes", CONTAINER_ID]
        assert container["exists"]
        container["exists"] = False
        container["remove_calls"] += 1
        return SimpleNamespace(returncode=0, stdout=b"")

    with (
        patch.object(restore, "_docker_text", side_effect=docker_text),
        patch.object(restore, "_docker", side_effect=docker),
    ):
        assert restore.cleanup_isolated_restore(environment) == 0
        assert not workspace.exists()
        assert not container["exists"]

        assert restore.cleanup_isolated_restore(environment) == 0
        assert not workspace.exists()
        assert not container["exists"]

    assert container == {"exists": False, "inspect_calls": 1, "remove_calls": 1, "list_calls": 4}
    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert summary.count("- Cleanup final da restauração isolada: `verified`") == 1
    assert str(tmp_path) not in summary


def test_cleanup_operation_returns_failure_when_identity_is_unverified(tmp_path: Path) -> None:
    environment = _environment(tmp_path)
    with (
        patch.object(
            restore,
            "_cleanup_owned_container",
            side_effect=restore.RestoreError("restore_cleanup_unverified"),
        ),
        patch.object(restore, "_cleanup_temp_workspace"),
    ):
        assert restore.cleanup_isolated_restore(environment) == 1

    summary = Path(environment["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
    assert "- Cleanup final da restauração isolada: `unverified`" in summary


def test_host_runtime_environment_reads_only_fixed_private_sources(tmp_path: Path, monkeypatch) -> None:
    config_dir = tmp_path / "fixed-config"
    config_dir.mkdir()
    repository = config_dir / "repository"
    password = config_dir / "restic-password"
    rclone = config_dir / "rclone.conf"
    repository.write_text("rclone:fixture:global-postgresql\n", encoding="ascii")
    password.write_text("synthetic-password\n", encoding="ascii")
    rclone.write_text("[global_backup]\ntype = local\n", encoding="ascii")
    for path in (repository, password, rclone):
        path.chmod(0o600)
    code_root = tmp_path / "pinned-code-root"
    code_root.mkdir()
    monkeypatch.setattr(restore, "HOST_CONFIG_DIR", config_dir)
    monkeypatch.setattr(restore, "HOST_REPOSITORY_FILE", repository)
    monkeypatch.setattr(restore, "HOST_RESTIC_PASSWORD_FILE", password)
    monkeypatch.setattr(restore, "HOST_RCLONE_CONFIG_FILE", rclone)
    monkeypatch.setattr(restore, "HOST_CODE_ROOT", code_root)
    monkeypatch.setattr(restore, "HOST_TEMP_ROOT", tmp_path)
    monkeypatch.setattr(restore, "_private_metadata", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(restore, "_validate_private_file_info", lambda _info: None)

    environment = restore._host_runtime_environment(RUN_ID, ATTEMPT, SHA, platform_posix=True)

    assert environment["GLOBAL_POSTGRESQL_BACKUP_REPOSITORY"] == "rclone:fixture:global-postgresql"
    assert environment["GLOBAL_POSTGRESQL_BACKUP_RESTIC_PASSWORD_FILE"] == str(password)
    assert environment["GLOBAL_POSTGRESQL_BACKUP_RCLONE_CONFIG_FILE"] == str(rclone)
    assert environment["GLOBAL_POSTGRESQL_BACKUP_CODE_ROOT"] == str(code_root)
    assert environment["RUNNER_TEMP"] == str(tmp_path)
    assert "synthetic-password" not in str(environment)
    assert "type = local" not in str(environment)


@pytest.mark.parametrize(
    ("mode", "uid", "gid", "links"),
    [(0o644, 0, 0, 1), (0o600, 1000, 0, 1), (0o600, 0, 1000, 1), (0o600, 0, 0, 2)],
)
def test_private_runtime_file_rejects_non_root_or_linked_metadata(mode, uid, gid, links) -> None:
    info = SimpleNamespace(st_mode=stat.S_IFREG | mode, st_uid=uid, st_gid=gid, st_nlink=links)
    with pytest.raises(restore.RestoreError, match="restore_configuration_metadata_invalid"):
        restore._validate_private_file_info(info)


@pytest.mark.parametrize(("mode", "uid", "gid"), [(0o755, 0, 0), (0o700, 1000, 0), (0o700, 0, 1000)])
def test_private_runtime_directory_rejects_insecure_metadata(mode, uid, gid) -> None:
    info = SimpleNamespace(st_mode=stat.S_IFDIR | mode, st_uid=uid, st_gid=gid)
    with pytest.raises(restore.RestoreError, match="restore_configuration_metadata_invalid"):
        restore._validate_private_directory_info(info)


@pytest.mark.parametrize("approved_id", ["", SNAPSHOT_ID])
def test_execute_protected_emits_only_sanitized_receipt(monkeypatch, capsys, approved_id) -> None:
    _mark_pinned_sources(monkeypatch)
    monkeypatch.setattr(restore, "_host_runtime_environment", lambda *_args: {"synthetic": "private-value"})

    def execute(_environment, *, write_summary, receipt_sink, expected_snapshot_id):
        assert write_summary is False
        assert expected_snapshot_id == approved_id
        receipt_sink.update(_base_protected_receipt())
        return 0

    monkeypatch.setattr(restore, "execute_isolated_restore", execute)
    assert restore.execute_protected_restore(RUN_ID, ATTEMPT, SHA, expected_snapshot_id=approved_id) == 0
    output = capsys.readouterr().out
    receipt = json.loads(output)
    assert receipt == _base_protected_receipt()
    assert SNAPSHOT_ID in output
    assert ARCHIVE_SHA256 in output
    assert restore._restore_target_identity(RUN_ID, ATTEMPT) in output
    assert CONTAINER_ID not in output
    assert "private-value" not in output


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("error_code", "restore_internal_error"),
        ("postgres_version", ""),
        ("schema_head", ""),
        ("cleanup", "unverified"),
        ("snapshot_created_at_utc", "invalid"),
        ("archive_sha256", "private-content"),
        ("archive_size_bytes", True),
        ("target_identity", "host-container-id"),
        ("started_at_utc", "2026-11-29T10:00:00+00:00"),
        ("completed_at_utc", "not-a-time"),
        ("duration_ms", True),
    ],
)
def test_protected_receipt_rejects_incomplete_or_unsafe_validated_result(field: str, value: object) -> None:
    receipt = _base_protected_receipt()
    receipt[field] = value

    with pytest.raises(restore.RestoreError, match="restore_receipt_invalid"):
        restore._protected_receipt(receipt)


@pytest.mark.parametrize(
    ("status", "cleanup"),
    [("cleanup_verified", "unverified"), ("cleanup_unverified", "verified")],
)
def test_protected_receipt_rejects_cleanup_status_mismatch(status: str, cleanup: str) -> None:
    receipt = _base_protected_receipt(status=status)
    receipt.update({
        "error_code": "restore_cleanup_unverified" if status == "cleanup_unverified" else "",
        "snapshot_id": "",
        "snapshot_created_at_utc": "",
        "archive_sha256": "",
        "archive_size_bytes": 0,
        "postgres_version": "",
        "schema_head": "",
        "cleanup": cleanup,
    })

    with pytest.raises(restore.RestoreError, match="restore_receipt_invalid"):
        restore._protected_receipt(receipt)


def test_execute_protected_fails_closed_on_fixed_config_error(monkeypatch, capsys) -> None:
    _mark_pinned_sources(monkeypatch)

    def configuration_missing(*_args, **_kwargs):
        raise restore.RestoreError("restore_configuration_metadata_invalid")

    monkeypatch.setattr(restore, "_host_runtime_environment", configuration_missing)

    assert restore.execute_protected_restore(RUN_ID, ATTEMPT, SHA) == 1
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "failed"
    assert receipt["error_code"] == "restore_configuration_metadata_invalid"
    assert receipt["cleanup"] == "unverified"


def test_cleanup_protected_returns_only_minimal_run_receipt(monkeypatch, capsys, tmp_path: Path) -> None:
    _mark_pinned_sources(monkeypatch)
    monkeypatch.setattr(restore, "HOST_TEMP_ROOT", tmp_path)

    def cleanup(environment, *, write_summary, receipt_sink):
        assert environment["GITHUB_RUN_ID"] == RUN_ID
        assert environment["GITHUB_RUN_ATTEMPT"] == ATTEMPT
        assert write_summary is False
        receipt_sink.update(_base_protected_receipt(status="cleanup_verified"))
        receipt_sink.update({
            "snapshot_id": "", "snapshot_created_at_utc": "", "archive_sha256": "", "archive_size_bytes": 0,
            "postgres_version": "", "schema_head": "",
        })
        return 0

    monkeypatch.setattr(restore, "cleanup_isolated_restore", cleanup)
    assert restore.cleanup_protected_restore(RUN_ID, ATTEMPT, SHA) == 0
    output = capsys.readouterr().out
    receipt = json.loads(output)
    assert receipt["status"] == "cleanup_verified"
    assert receipt["snapshot_id"] == ""
    assert receipt["archive_sha256"] == ""
    assert restore._restore_target_identity(RUN_ID, ATTEMPT) in output
    assert str(tmp_path) not in output


def test_execute_protected_fails_closed_without_matching_pinned_engine(monkeypatch, capsys) -> None:
    runtime = patch.object(restore, "_host_runtime_environment")
    with runtime as host_environment:
        assert restore.execute_protected_restore(RUN_ID, ATTEMPT, SHA) == 1

    host_environment.assert_not_called()
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "failed"
    assert receipt["error_code"] == "restore_pinned_source_mismatch"


def test_cleanup_protected_fails_closed_without_matching_pinned_engine(monkeypatch, capsys) -> None:
    cleanup = patch.object(restore, "cleanup_isolated_restore")
    with cleanup as isolated_cleanup:
        assert restore.cleanup_protected_restore(RUN_ID, ATTEMPT, SHA) == 1

    isolated_cleanup.assert_not_called()
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "cleanup_unverified"
    assert receipt["error_code"] == "restore_pinned_source_mismatch"


@pytest.mark.parametrize(
    "selector",
    (
        "--target",
        "--database-url",
        "--repository",
        "--snapshot-id",
        "--restic-password-file",
        "--rclone-config-file",
        "--config",
    ),
)
def test_protected_cli_rejects_caller_selected_restore_inputs(
    selector: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with (
        patch.object(restore, "execute_protected_restore") as execute,
        pytest.raises(SystemExit) as error,
    ):
        restore.main(
            [
                "execute-protected",
                "--run-id",
                RUN_ID,
                "--attempt",
                ATTEMPT,
                "--sha",
                SHA,
                selector,
                "synthetic-value",
            ]
        )

    assert error.value.code == 2
    execute.assert_not_called()
    assert selector in capsys.readouterr().err
