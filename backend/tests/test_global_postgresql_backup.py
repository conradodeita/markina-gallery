from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import global_postgresql_backup as backup


class _CaptureInput:
    def __init__(self) -> None:
        self.parts: list[bytes] = []
        self.closed = False

    def write(self, value: bytes) -> int:
        self.parts.append(value)
        return len(value)

    def close(self) -> None:
        self.closed = True

    def getvalue(self) -> bytes:
        return b"".join(self.parts)


class _FakeProcess:
    def __init__(
        self,
        *,
        stdout: bytes = b"",
        returncode: int = 0,
        has_stdin: bool = False,
    ) -> None:
        self.stdout = io.BytesIO(stdout)
        self.stdin = _CaptureInput() if has_stdin else None
        self.returncode = returncode
        self.terminated = False

    def wait(self) -> int:
        return self.returncode

    def poll(self) -> int | None:
        return self.returncode if not self.terminated else -15

    def terminate(self) -> None:
        self.terminated = True


def _make_config(tmp_path: Path) -> backup.GlobalPostgreSQLBackupConfig:
    repository_root = tmp_path / "checkout"
    repository_root.mkdir()
    private = tmp_path / "private"
    private.mkdir()
    password = private / "restic-password"
    rclone = private / "rclone.conf"
    password.write_text("fixture-only", encoding="utf-8")
    rclone.write_text("[local]\ntype = local\n", encoding="utf-8")
    if os.name == "posix":
        password.chmod(0o600)
        rclone.chmod(0o600)
    return backup.GlobalPostgreSQLBackupConfig(
        repository="rclone:local:synthetic-global-backup",
        restic_password_file=password,
        rclone_config_file=rclone,
        repository_root=repository_root,
    )


@pytest.mark.parametrize("consumer_status", [0, 1])
@pytest.mark.parametrize("close_also_breaks", [False, True])
def test_readback_drains_full_archive_after_list_consumer_exits(
    tmp_path: Path, consumer_status: int, close_also_breaks: bool,
) -> None:
    archive = b"synthetic-archive-block" * 100000

    class EarlyExitInput:
        def write(self, _value: bytes) -> int:
            raise BrokenPipeError("list consumer already exited")

        def close(self) -> None:
            if close_also_breaks:
                raise BrokenPipeError("buffered close after consumer exit")

    class Producer(_FakeProcess):
        def wait(self) -> int:
            # Waiting before draining a live producer can block on pipe_write.
            assert self.stdout.closed, "producer must be drained before waiting"
            return 0

    producer = Producer(stdout=archive)
    consumer = _FakeProcess(returncode=consumer_status)
    consumer.stdin = EarlyExitInput()
    with patch.object(backup, "_start", side_effect=[producer, consumer]):
        digest, size, status = backup._readback_archive(
            config=_make_config(tmp_path), restic_env={}, snapshot_id="a" * 64,
        )
    assert digest == backup.hashlib.sha256(archive).hexdigest()
    assert size == len(archive)
    assert status == consumer_status


def test_readback_drains_real_pipe_after_consumer_reads_only_header(tmp_path: Path) -> None:
    archive = b"synthetic-pipe-block" * 300000
    producer = subprocess.Popen(
        [sys.executable, "-c",
         ("import os,sys,threading; threading.Timer(10, lambda: os._exit(99)).start(); "
         "sys.stdout.buffer.write(b'synthetic-pipe-block'*300000); "
          "sys.stdout.buffer.flush(); os._exit(0)")],
        stdout=subprocess.PIPE,
    )
    consumer = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
        stdin=subprocess.PIPE,
    )
    try:
        with patch.object(backup, "_start", side_effect=[producer, consumer]):
            digest, size, status = backup._readback_archive(
                config=_make_config(tmp_path), restic_env={}, snapshot_id="a" * 64,
            )
        assert (digest, size, status) == (backup.hashlib.sha256(archive).hexdigest(), len(archive), 0)
    finally:
        for child in (producer, consumer):
            if child.poll() is None:
                child.kill()
            child.wait(timeout=10)


def test_rejects_non_rclone_or_traversal_repository(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    for repository in (
        "local:C:/outside",
        "rclone:local:/absolute/path",
        "rclone:local:synthetic/../outside",
        "rclone:local:synthetic//backup",
    ):
        with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
            backup._validate_config(
                config.__class__(**{**config.__dict__, "repository": repository})
            )
        assert str(error.value) == "configuration_invalid"


def test_rejects_secret_files_inside_checkout_or_with_broad_posix_mode(
    tmp_path: Path,
) -> None:
    config = _make_config(tmp_path)
    internal = config.repository_root / "secret"
    internal.write_text("fixture-only", encoding="utf-8")
    if os.name == "posix":
        internal.chmod(0o600)
    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup._resolved_external_file(internal, config.repository_root)
    assert str(error.value) == "configuration_invalid"

    if os.name == "posix":
        config.rclone_config_file.chmod(0o644)
        with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
            backup._validate_config(config)
        assert str(error.value) == "configuration_invalid"


def test_connection_url_omits_password_and_rejects_unknown_query_parameters() -> None:
    database_url, libpq_url = backup._database_url_without_password(
        "postgresql+psycopg://fixture_user:fixture-only@db.local/testdb?sslmode=require"
    )
    assert database_url.password == "fixture-only"
    assert libpq_url.drivername == "postgresql"
    assert "fixture-only" not in libpq_url.render_as_string(hide_password=False)

    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup._database_url_without_password(
            "postgresql://fixture_user:fixture-only@db.local/testdb?password=leak"
        )
    assert str(error.value) == "database_configuration_invalid"


def test_connection_url_preserves_encoded_components_without_external_parser() -> None:
    database_url, libpq_url = backup._database_url_without_password(
        "postgresql+psycopg://fixture%40user:p%3A%2F%40ss@"
        "[2001:db8::5]:5433/test%20db?sslmode=require&application_name=synthetic"
    )

    assert database_url.username == "fixture@user"
    assert database_url.password == "p:/@ss"
    assert database_url.host == "2001:db8::5"
    assert database_url.port == 5433
    assert database_url.database == "test db"
    assert libpq_url.render_as_string(hide_password=False) == (
        "postgresql://fixture%40user@[2001:db8::5]:5433/test%20db"
        "?application_name=synthetic&sslmode=require"
    )


def test_child_environment_preserves_platform_paths_but_omits_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", "C:/synthetic/app-data")
    monkeypatch.setenv("RESTIC_PASSWORD", "fixture-only")
    child_environment = backup._base_environment()
    assert child_environment["LOCALAPPDATA"] == "C:/synthetic/app-data"
    assert "RESTIC_PASSWORD" not in child_environment


@pytest.mark.parametrize("fraction,microsecond", [
    ("1", 100000), ("123", 123000), ("123456", 123456), ("123456789", 123456),
])
@pytest.mark.parametrize("zone,utc_hour", [("Z", 8), ("-03:00", 11)])
def test_restic_timestamp_matches_microsecond_precision_on_python310(
    fraction: str, microsecond: int, zone: str, utc_hour: int,
) -> None:
    class Python310DateTime:
        @staticmethod
        def fromisoformat(value: str) -> datetime:
            # Observed on Python 3.10.12: fractions must have 3 or 6 digits.
            match = backup.re.search(r"\.(\d+)(?=[+-]\d{2}:\d{2}$)", value)
            if match and len(match.group(1)) not in (3, 6):
                raise ValueError("Python3.10 fractional precision")
            return datetime.fromisoformat(value)

    payload = json.dumps([{
        "id": "a" * 64, "time": f"2026-12-02T08:33:39.{fraction}{zone}",
        "tags": ["global-postgresql"],
    }])
    with patch.object(backup, "datetime", Python310DateTime):
        snapshots = backup._parse_restic_snapshots(payload)
    assert snapshots[0].created_at == datetime(2026, 12, 2, utc_hour, 33, 39, microsecond, tzinfo=UTC)


def test_validates_exact_pinned_tool_versions() -> None:
    config = backup.GlobalPostgreSQLBackupConfig(
        repository="rclone:local:synthetic-global-backup",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("."),
    )
    outputs = {
        ("pg_dump", "--version"): "pg_dump (PostgreSQL) 17.11",
        ("pg_restore", "--version"): "pg_restore (PostgreSQL) 17.11",
        ("restic", "version"): "restic 0.20.0 compiled with go1.24.1",
        ("rclone", "version"): "rclone v1.76.0",
    }

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        executable = Path(args[0]).name
        key = (executable, *args[1:])
        return subprocess.CompletedProcess(args, 0, outputs[key], "")

    with (
        patch.object(backup.shutil, "which", side_effect=lambda value: value),
        patch.object(backup.subprocess, "run", side_effect=fake_run),
    ):
        backup._validate_tool_versions(config)


def test_tool_version_error_is_sanitized() -> None:
    config = backup.GlobalPostgreSQLBackupConfig(
        repository="rclone:local:synthetic-global-backup",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("."),
    )
    failure = subprocess.CalledProcessError(1, "restic", stderr="fixture-only leaked text")
    with (
        patch.object(backup.shutil, "which", return_value="restic.exe"),
        patch.object(backup.subprocess, "run", side_effect=failure),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup._validate_tool_versions(config)
    assert str(error.value) == "tool_version_unverified"
    assert "fixture-only" not in str(error.value)


def test_password_file_uses_owner_only_permissions_and_is_removed() -> None:
    if os.name != "posix":
        pytest.skip("permissões POSIX do runtime Linux não estão disponíveis no Windows")
    database_url, _ = backup._database_url_without_password(
        "postgresql://fixture_user:fixture-only@db.local/testdb"
    )
    with backup._temporary_pgpass(database_url) as path:
        assert path is not None
        assert path.exists()
        assert path.stat().st_mode & 0o077 == 0
    assert path is not None and not path.exists()


def test_pgpass_keeps_host_and_port_wildcards_and_escapes_delimiters() -> None:
    database_url, _ = backup._database_url_without_password(
        "postgresql://fixture_user:fixture-only@db.local/testdb"
    )
    assert backup._pgpass_line(database_url) == b"db.local:*:testdb:fixture_user:fixture-only"
    assert backup._pgpass_escape("value:*\\tail") == "value\\:*\\\\tail"


def test_pgpass_rejects_line_breaks_in_database_credentials() -> None:
    database_url, _ = backup._database_url_without_password(
        "postgresql://fixture_user:line%0Abreak@db.local/testdb"
    )
    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup._pgpass_line(database_url)
    assert str(error.value) == "database_configuration_invalid"


@pytest.mark.parametrize("stdout", [b"[]\n", b"null\n", b'"summary"\n'])
def test_snapshot_id_rejects_non_object_json_sanitized(stdout: bytes) -> None:
    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup._snapshot_id(stdout)
    assert str(error.value) == "snapshot_create_failed"


def test_backup_streams_dump_and_checks_decrypted_readback(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    archive = b"synthetic custom PostgreSQL archive"
    snapshot = b'{"message_type":"summary","snapshot_id":"abcdef0123456789"}\n'
    dump_process = _FakeProcess(stdout=archive)
    backup_process = _FakeProcess(stdout=snapshot, has_stdin=True)
    readback_process = _FakeProcess(stdout=archive)
    restore_process = _FakeProcess(has_stdin=True)
    processes = [backup_process, dump_process, readback_process, restore_process]
    calls: list[tuple[list[str], dict[str, object]]] = []
    published: list[dict[str, object]] = []

    def fake_start(args: list[str], **kwargs: object) -> _FakeProcess:
        calls.append((args, kwargs))
        return processes.pop(0)

    database_url = "postgresql+psycopg://fixture_user:fixture-only@db.local/testdb?sslmode=require"
    with (
        patch.object(backup, "_validate_tool_versions"),
        patch.object(backup, "_temporary_pgpass", return_value=nullcontext(None)),
        patch.object(backup, "_start", side_effect=fake_start),
        patch.object(
            backup,
            "_publish_validated_snapshot_manifest",
            side_effect=lambda **values: published.append(values),
        ),
    ):
        receipt = backup.create_global_postgresql_backup(database_url, config)

    assert receipt.snapshot_id == "abcdef0123456789"
    assert receipt.dump_size_bytes == len(archive)
    assert receipt.verified is True
    assert backup_process.stdin is not None
    assert backup_process.stdin.closed
    assert backup_process.stdin.getvalue() == archive
    assert restore_process.stdin is not None
    assert restore_process.stdin.getvalue() == archive

    restic_args, restic_kwargs = calls[0]
    pg_dump_args, pg_dump_kwargs = calls[1]
    assert "fixture-only" not in " ".join(pg_dump_args)
    assert "--format=custom" in pg_dump_args
    assert "PGPASSFILE" not in pg_dump_kwargs["env"]

    assert restic_args[restic_args.index("-r") + 1] == config.repository
    assert "--stdin" in restic_args
    assert "--stdin-filename" in restic_args
    assert "--tag" in restic_args
    restic_env = restic_kwargs["env"]
    assert restic_env["RESTIC_PASSWORD_FILE"] == str(config.restic_password_file)
    assert restic_env["RCLONE_CONFIG"] == str(config.rclone_config_file)
    assert "DATABASE_URL" not in restic_env
    assert "PGPASSFILE" not in restic_env
    assert len(published) == 1
    assert published[0]["snapshot_id"] == receipt.snapshot_id
    assert published[0]["archive_size_bytes"] == len(archive)
    assert published[0]["archive_sha256"] == backup.hashlib.sha256(archive).hexdigest()


def _validation_manifest(
    snapshot_id: str,
    archive: bytes,
    *,
    validated_at: str = "2026-11-28T12:00:00Z",
) -> bytes:
    return (
        json.dumps(
            {
                "version": backup.VALIDATION_MANIFEST_VERSION,
                "status": "validated",
                "snapshot_id": snapshot_id,
                "archive_filename": backup.ARCHIVE_FILENAME,
                "archive_size_bytes": len(archive),
                "archive_sha256": backup.hashlib.sha256(archive).hexdigest(),
                "validated_at": validated_at,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _validated_snapshot(
    snapshot_id: str,
    timestamp: str,
    *,
    tags: tuple[str, ...] = (backup.SNAPSHOT_TAG,),
) -> backup._ResticSnapshot:
    return backup._ResticSnapshot(
        snapshot_id=snapshot_id,
        created_at=datetime.fromisoformat(
            f"{timestamp[:-1]}+00:00" if timestamp.endswith("Z") else timestamp
        ),
        tags=tags,
    )


def _stub_snapshot_resolution(
    monkeypatch: pytest.MonkeyPatch,
    *,
    config: backup.GlobalPostgreSQLBackupConfig,
    inventory: list[backup._ResticSnapshot],
    marker: bytes,
    readback: tuple[str, int, int],
) -> list[list[str]]:
    restic_commands: list[list[str]] = []
    monkeypatch.setattr(backup, "_validate_tool_versions", lambda _config: None)
    monkeypatch.setattr(backup, "_command_environment", lambda *_args, **_kwargs: ({}, {}))
    monkeypatch.setattr(
        backup,
        "_restic_snapshot_inventory",
        lambda **_kwargs: inventory,
    )
    monkeypatch.setattr(
        backup,
        "_run_rclone_manifest_command",
        lambda **_kwargs: marker,
    )

    def run_restic(**kwargs: object) -> None:
        restic_commands.append(kwargs["args"])

    monkeypatch.setattr(backup, "_run_restic_retention_command", run_restic)
    monkeypatch.setattr(backup, "_readback_archive", lambda **_kwargs: readback)
    return restic_commands


def test_manifest_parser_rejects_duplicate_keys_and_oversized_payload() -> None:
    valid = _validation_manifest("a" * 64, b"archive")
    duplicate = valid.replace(b'"status":"validated"', b'"status":"failed","status":"validated"')
    for payload in (duplicate, b" " * 4097):
        with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
            backup._parse_validation_manifest(payload)
        assert str(error.value) == "validation_manifest_invalid"


def test_manifest_publish_reads_back_exact_bounded_object(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    archive = b"synthetic archive"
    calls: list[tuple[list[str], dict[str, object]]] = []
    payloads: list[bytes] = []

    def fake_run(args: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append((args, kwargs))
        if args[1] == "rcat":
            payloads.append(kwargs["input"])
            return SimpleNamespace(returncode=0, stdout=None)
        return SimpleNamespace(returncode=0, stdout=payloads[-1])

    with (
        patch.object(backup.shutil, "which", return_value="rclone"),
        patch.object(backup.subprocess, "run", side_effect=fake_run),
    ):
        backup._publish_validated_snapshot_manifest(
            config=config,
            restic_environment={},
            snapshot_id="a" * 64,
            archive_size_bytes=len(archive),
            archive_sha256=backup.hashlib.sha256(archive).hexdigest(),
            validated_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )

    assert len(calls) == 2
    assert calls[0][0][1] == "rcat"
    assert calls[1][0][1:4] == ["cat", "--head", "4097"]
    assert calls[0][0][-1] == calls[1][0][-1]
    assert calls[0][0][-1].endswith(".control/global-postgresql-latest.json")
    assert calls[0][1]["input"] == payloads[0]
    assert json.loads(payloads[0])["snapshot_id"] == "a" * 64
    assert calls[0][1]["stderr"] == subprocess.DEVNULL


def test_snapshot_resolver_returns_only_latest_snapshot_with_matching_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _make_config(tmp_path)
    archive = b"validated synthetic archive"
    old_id = "1" * 64
    latest_id = "2" * 64
    inventory = [
        _validated_snapshot(old_id, "2026-11-27T10:00:00Z"),
        _validated_snapshot(latest_id, "2026-11-28T10:00:00Z"),
    ]
    commands = _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=inventory,
        marker=_validation_manifest(latest_id, archive),
        readback=(backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )

    resolved = backup.resolve_latest_validated_global_postgresql_snapshot(config)

    assert resolved.snapshot_id == latest_id
    assert resolved.created_at == inventory[-1].created_at
    assert resolved.archive_size_bytes == len(archive)
    assert commands == [["check"]]


@pytest.mark.parametrize("matches", [True, False])
def test_snapshot_resolver_checks_approved_id_before_archive_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, matches: bool,
) -> None:
    config = _make_config(tmp_path)
    archive = b"validated synthetic archive"
    actual = "a" * 64
    _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=[_validated_snapshot(actual, "2026-11-28T10:00:00Z")],
        marker=_validation_manifest(actual, archive),
        readback=(backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )
    with patch.object(backup, "_readback_archive", wraps=backup._readback_archive) as readback:
        if matches:
            resolved = backup.resolve_latest_validated_global_postgresql_snapshot(
                config, expected_snapshot_id=actual,
            )
            assert resolved.snapshot_id == actual
            readback.assert_called_once()
        else:
            with pytest.raises(backup.GlobalPostgreSQLBackupError, match="expected_snapshot_changed"):
                backup.resolve_latest_validated_global_postgresql_snapshot(
                    config, expected_snapshot_id="b" * 64,
                )
            readback.assert_not_called()


def test_snapshot_resolver_can_validate_with_isolated_container_pg_restore(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _make_config(tmp_path)
    archive = b"validated synthetic archive"
    snapshot_id = "a" * 64
    inventory = [_validated_snapshot(snapshot_id, "2026-11-28T10:00:00Z")]
    commands = _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=inventory,
        marker=_validation_manifest(snapshot_id, archive),
        readback=(backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )
    monkeypatch.setattr(backup, "_validate_restic_rclone_versions", lambda _config: None)
    version_calls: list[list[str]] = []

    def validate_restore_command(
        _config: backup.GlobalPostgreSQLBackupConfig,
        prefix: tuple[str, ...],
    ) -> None:
        version_calls.append([*prefix, "pg_restore", "--version"])

    monkeypatch.setattr(backup, "_validate_pg_restore_command", validate_restore_command)
    readback_calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        backup,
        "_readback_archive",
        lambda **kwargs: readback_calls.append(kwargs["pg_restore_command_prefix"])
        or (backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )

    result = backup.resolve_latest_validated_global_postgresql_snapshot(
        config,
        pg_restore_command_prefix=(
            "docker",
            "exec",
            "--interactive",
            "--user",
            "postgres",
            "fixture-container",
        ),
    )

    assert result.snapshot_id == snapshot_id
    assert version_calls == [
        ["docker", "exec", "--interactive", "--user", "postgres", "fixture-container", "pg_restore", "--version"]
    ]
    assert readback_calls == [
        ("docker", "exec", "--interactive", "--user", "postgres", "fixture-container")
    ]
    assert commands == [["check"]]


def test_snapshot_resolver_does_not_fallback_when_newest_lacks_matching_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _make_config(tmp_path)
    archive = b"older validated archive"
    old_id = "1" * 64
    latest_id = "2" * 64
    inventory = [
        _validated_snapshot(old_id, "2026-11-27T10:00:00Z"),
        _validated_snapshot(latest_id, "2026-11-28T10:00:00Z"),
    ]
    _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=inventory,
        marker=_validation_manifest(old_id, archive),
        readback=(backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )
    readback = patch.object(backup, "_readback_archive")

    with readback as readback_mock, pytest.raises(
        backup.GlobalPostgreSQLBackupError
    ) as error:
        backup.resolve_latest_validated_global_postgresql_snapshot(config)

    assert str(error.value) == "latest_snapshot_not_validated"
    readback_mock.assert_not_called()


@pytest.mark.parametrize(
    ("inventory", "expected_code"),
    [
        ([], "snapshot_unavailable"),
        (
            [_validated_snapshot("1" * 64, "2026-11-28T10:00:00Z", tags=("other",))],
            "snapshot_inventory_ambiguous",
        ),
        (
            [
                _validated_snapshot("1" * 64, "2026-11-28T10:00:00Z"),
                _validated_snapshot("2" * 64, "2026-11-28T10:00:00Z"),
            ],
            "snapshot_selection_ambiguous",
        ),
    ],
)
def test_snapshot_resolver_fails_closed_for_missing_or_ambiguous_inventory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    inventory: list[backup._ResticSnapshot],
    expected_code: str,
) -> None:
    config = _make_config(tmp_path)
    calls: list[str] = []
    monkeypatch.setattr(backup, "_validate_tool_versions", lambda _config: None)
    monkeypatch.setattr(backup, "_command_environment", lambda *_args, **_kwargs: ({}, {}))
    monkeypatch.setattr(backup, "_restic_snapshot_inventory", lambda **_kwargs: inventory)
    monkeypatch.setattr(
        backup,
        "_run_rclone_manifest_command",
        lambda **_kwargs: calls.append("marker") or b"{}",
    )

    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup.resolve_latest_validated_global_postgresql_snapshot(config)

    assert str(error.value) == expected_code
    assert calls == []


def test_snapshot_resolver_rejects_readback_mismatch_and_check_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _make_config(tmp_path)
    archive = b"expected archive"
    snapshot_id = "a" * 64
    inventory = [_validated_snapshot(snapshot_id, "2026-11-28T10:00:00Z")]
    _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=inventory,
        marker=_validation_manifest(snapshot_id, archive),
        readback=("0" * 64, len(archive), 0),
    )

    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup.resolve_latest_validated_global_postgresql_snapshot(config)
    assert str(error.value) == "snapshot_readback_failed"

    _stub_snapshot_resolution(
        monkeypatch,
        config=config,
        inventory=inventory,
        marker=_validation_manifest(snapshot_id, archive),
        readback=(backup.hashlib.sha256(archive).hexdigest(), len(archive), 0),
    )

    def fail_check(**_kwargs: object) -> None:
        raise backup.GlobalPostgreSQLBackupError("snapshot_check_failed")

    monkeypatch.setattr(backup, "_run_restic_retention_command", fail_check)
    with pytest.raises(backup.GlobalPostgreSQLBackupError) as error:
        backup.resolve_latest_validated_global_postgresql_snapshot(config)
    assert str(error.value) == "snapshot_check_failed"


def test_readback_mismatch_is_not_reported_as_verified(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    dump_process = _FakeProcess(stdout=b"original archive")
    backup_process = _FakeProcess(
        stdout=b'{"message_type":"summary","snapshot_id":"abcdef0123456789"}\n',
        has_stdin=True,
    )
    readback_process = _FakeProcess(stdout=b"different archive")
    restore_process = _FakeProcess(has_stdin=True)
    processes = [backup_process, dump_process, readback_process, restore_process]

    with (
        patch.object(backup, "_validate_tool_versions"),
        patch.object(backup, "_start", side_effect=processes),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup.create_global_postgresql_backup("postgresql://fixture_user@db.local/testdb", config)

    assert str(error.value) == "snapshot_readback_failed"


def test_backup_failure_returns_only_static_sanitized_code(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    dump_process = _FakeProcess(stdout=b"partial dump", returncode=7)
    backup_process = _FakeProcess(stdout=b"", has_stdin=True)
    with (
        patch.object(backup, "_validate_tool_versions"),
        patch.object(
            backup,
            "_start",
            side_effect=[backup_process, dump_process],
        ),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup.create_global_postgresql_backup("postgresql://fixture_user@db.local/testdb", config)
    assert str(error.value) == "pg_dump_failed"


def _snapshot(snapshot_id: str, *, time: str, tags: list[str] | None = None) -> dict[str, object]:
    return {
        "id": snapshot_id,
        "time": time,
        "tags": tags if tags is not None else [backup.SNAPSHOT_TAG],
    }


def test_retention_forgets_only_older_global_ids_then_prunes_and_verifies(
    tmp_path: Path,
) -> None:
    config = _make_config(tmp_path)
    old = "1" * 64
    current = "2" * 64
    snapshots = [
        json.dumps(
            [
                _snapshot(old, time="2026-11-26T10:00:00Z"),
                _snapshot(current, time="2026-11-27T10:00:00Z"),
            ]
        ),
        json.dumps([_snapshot(current, time="2026-11-27T10:00:00Z")]),
        json.dumps([_snapshot(current, time="2026-11-27T10:00:00Z")]),
    ]
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> SimpleNamespace:
        calls.append(args)
        if "snapshots" in args:
            return SimpleNamespace(returncode=0, stdout=snapshots.pop(0))
        return SimpleNamespace(returncode=0, stdout="")

    with (
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", side_effect=fake_run),
    ):
        receipt = backup.apply_global_postgresql_backup_retention(config, current[:16])

    assert receipt.snapshot_id == current
    assert receipt.removed_snapshot_count == 1
    assert [call[3] for call in calls] == ["snapshots", "forget", "snapshots", "prune", "snapshots"]
    forget_call = calls[1]
    assert old in forget_call
    assert current not in forget_call
    assert snapshots == []


@pytest.mark.parametrize(
    ("inventory", "expected_code"),
    [
        (
            [
                _snapshot("1" * 64, time="2026-11-26T10:00:00Z", tags=["media-archive"]),
                _snapshot("2" * 64, time="2026-11-27T10:00:00Z"),
            ],
            "retention_scope_ambiguous",
        ),
        (
            [
                _snapshot("1" * 64, time="2026-11-28T10:00:00Z"),
                _snapshot("2" * 64, time="2026-11-27T10:00:00Z"),
            ],
            "retention_target_not_latest",
        ),
        (
            [{"id": "truncated", "time": "bad", "tags": [backup.SNAPSHOT_TAG]}],
            "retention_inventory_invalid",
        ),
    ],
)
def test_retention_rejects_ambiguous_inventory_before_mutation(
    tmp_path: Path,
    inventory: list[dict[str, object]],
    expected_code: str,
) -> None:
    config = _make_config(tmp_path)
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> SimpleNamespace:
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout=json.dumps(inventory))

    with (
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", side_effect=fake_run),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup.apply_global_postgresql_backup_retention(config, "2" * 16)

    assert str(error.value) == expected_code
    assert all("forget" not in call and "prune" not in call for call in calls)


def test_retention_failure_never_passes_current_snapshot_to_forget(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    old = "1" * 64
    current = "2" * 64
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> SimpleNamespace:
        calls.append(args)
        if "snapshots" in args:
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(
                    [
                        _snapshot(old, time="2026-11-26T10:00:00Z"),
                        _snapshot(current, time="2026-11-27T10:00:00Z"),
                    ]
                ),
            )
        return SimpleNamespace(returncode=1, stdout="")

    with (
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", side_effect=fake_run),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup.apply_global_postgresql_backup_retention(config, current)

    assert str(error.value) == "retention_forget_failed"
    assert old in calls[1]
    assert current not in calls[1]


def test_retention_snapshot_presence_check_is_tagged_and_sanitized(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    current = "2" * 64
    result = SimpleNamespace(
        returncode=0,
        stdout=json.dumps([_snapshot(current, time="2026-11-27T10:00:00Z")]),
    )
    with (
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", return_value=result),
    ):
        assert backup.global_postgresql_backup_snapshot_is_present(config, current[:16])
        assert not backup.global_postgresql_backup_snapshot_is_present(config, "3" * 16)


def test_verify_snapshot_reloads_tagged_archive_and_checks_parsed_size(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    current = "4" * 64
    inventory = SimpleNamespace(
        returncode=0,
        stdout=json.dumps([_snapshot(current, time="2026-11-27T10:00:00Z")]),
    )
    with (
        patch.object(backup, "_validate_tool_versions"),
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", return_value=inventory),
        patch.object(
            backup,
            "_readback_archive",
            return_value=("a" * 64, 2048, 0),
        ) as readback,
    ):
        receipt = backup.verify_global_postgresql_backup_snapshot(config, current[:16], 2048)

    assert receipt == backup.GlobalPostgreSQLBackupReceipt(current, 2048, True)
    assert readback.call_args.kwargs["snapshot_id"] == current

    with (
        patch.object(backup, "_validate_tool_versions"),
        patch.object(backup, "_validate_restic_rclone_versions"),
        patch.object(backup.subprocess, "run", return_value=inventory),
        patch.object(backup, "_readback_archive", return_value=("b" * 64, 2049, 0)),
        pytest.raises(backup.GlobalPostgreSQLBackupError) as error,
    ):
        backup.verify_global_postgresql_backup_snapshot(config, current, 2048)

    assert str(error.value) == "snapshot_readback_failed"
