from __future__ import annotations

import json
import os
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


def test_docker_command_is_fixed_to_local_socket_and_ignores_remote_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        backup,
        "_base_environment",
        lambda: {"DOCKER_HOST": "tcp://remote.invalid:2376", "DOCKER_CONTEXT": "remote", "PATH": "fixture"},
    )

    assert restore._docker_command(["inspect", CONTAINER_ID]) == [
        "docker",
        "--host",
        "unix:///var/run/docker.sock",
        "inspect",
        CONTAINER_ID,
    ]
    assert restore._docker_environment() == {"PATH": "fixture"}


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
        patch.object(restore, "_create_isolated_postgres", return_value=CONTAINER_ID),
        patch.object(restore, "_wait_for_postgres", return_value="17.11.0"),
        patch.object(
            backup,
            "resolve_latest_validated_global_postgresql_snapshot",
            return_value=SimpleNamespace(snapshot_id=SNAPSHOT_ID),
        ),
        patch.object(backup, "_command_environment", return_value=(None, {})),
        patch.object(restore, "_stream_archive_to_postgres", side_effect=stream),
        patch.object(restore, "_read_restored_metadata", return_value=("17.11", "20261128_0129")),
        patch.object(restore, "_cleanup_owned_container") as cleanup_container,
    ):
        status = restore.execute_isolated_restore(environment)

    assert status == (0 if expected_status == "validated" else 1)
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
            return_value=SimpleNamespace(snapshot_id=SNAPSHOT_ID),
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
