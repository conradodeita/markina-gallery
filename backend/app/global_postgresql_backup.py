"""Fixed, secret-safe execution of a PostgreSQL global backup snapshot.

The daily scheduler supplies private runtime configuration; no user-controlled
command, path, repository option, or retention operation is accepted here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

UTC = timezone.utc  # noqa: UP017, RUF100 -- A ponte protegida do host usa Python 3.10.

PINNED_POSTGRESQL_MAJOR = 17
PINNED_RESTIC_VERSION = "0.20.0"
PINNED_RCLONE_VERSION = "1.76.0"
ARCHIVE_FILENAME = "global-postgresql.dump"
SNAPSHOT_TAG = "global-postgresql"
VALIDATION_MANIFEST_FILENAME = "global-postgresql-latest.json"
VALIDATION_MANIFEST_VERSION = 1

_REMOTE_PATTERN = re.compile(r"^rclone:([A-Za-z0-9_.-]+):([A-Za-z0-9_./-]+)$")
_VERSION_PATTERN = re.compile(r"\b[vV]?(\d+)\.(\d+)(?:\.(\d+))?\b")
_SAFE_LIBPQ_QUERY_KEYS = frozenset(
    {
        "application_name",
        "connect_timeout",
        "sslcert",
        "sslkey",
        "sslmode",
        "sslrootcert",
        "target_session_attrs",
    }
)


class GlobalPostgreSQLBackupError(RuntimeError):
    """Static error codes only; subprocess output and credentials are omitted."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class GlobalPostgreSQLBackupConfig:
    repository: str
    restic_password_file: Path
    rclone_config_file: Path
    repository_root: Path
    pg_dump_executable: str = "pg_dump"
    pg_restore_executable: str = "pg_restore"
    restic_executable: str = "restic"
    rclone_executable: str = "rclone"


@dataclass(frozen=True)
class GlobalPostgreSQLBackupReceipt:
    snapshot_id: str
    dump_size_bytes: int
    verified: bool


@dataclass(frozen=True)
class GlobalPostgreSQLBackupRetentionReceipt:
    snapshot_id: str
    removed_snapshot_count: int


@dataclass(frozen=True)
class GlobalPostgreSQLValidatedSnapshot:
    snapshot_id: str
    created_at: datetime
    archive_size_bytes: int
    archive_sha256: str
    validated_at: datetime


@dataclass(frozen=True)
class _DatabaseURL:
    drivername: str
    username: str | None
    password: str | None
    host: str | None
    port: int | None
    database: str | None
    query: dict[str, str]

    def get_backend_name(self) -> str:
        return self.drivername.split("+", 1)[0]

    def render_as_string(self, *, hide_password: bool = True) -> str:
        authority = ""
        if self.username is not None:
            authority = quote(self.username, safe="")
            if self.password is not None:
                password = "***" if hide_password else self.password
                authority += ":" + quote(password, safe="")
            authority += "@"
        if self.host is not None:
            host = f"[{self.host}]" if ":" in self.host and not self.host.startswith("[") else self.host
            authority += host
        if self.port is not None:
            authority += f":{self.port}"
        rendered = f"{self.drivername}://{authority}/{quote(self.database or '', safe='')}"
        if self.query:
            rendered += "?" + urlencode(sorted(self.query.items()))
        return rendered


@dataclass(frozen=True)
class _ResticSnapshot:
    snapshot_id: str
    created_at: datetime
    tags: tuple[str, ...]


def _resolved_external_file(path: Path, repository_root: Path) -> Path:
    try:
        resolved = path.expanduser().resolve(strict=True)
        root = repository_root.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise GlobalPostgreSQLBackupError("configuration_invalid") from None
    if not resolved.is_file() or resolved.is_relative_to(root):
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    try:
        mode = stat.S_IMODE(resolved.stat().st_mode)
    except OSError:
        raise GlobalPostgreSQLBackupError("configuration_invalid") from None
    if os.name == "posix" and mode & 0o077:
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    return resolved


def _validate_config(config: GlobalPostgreSQLBackupConfig) -> tuple[Path, Path]:
    match = _REMOTE_PATTERN.fullmatch(config.repository)
    if (
        match is None
        or match.group(2).startswith("/")
        or any(part in {"", ".", ".."} for part in match.group(2).split("/"))
    ):
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    if not config.repository_root.exists() or not config.repository_root.is_dir():
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    password_file = _resolved_external_file(config.restic_password_file, config.repository_root)
    rclone_config = _resolved_external_file(config.rclone_config_file, config.repository_root)
    if password_file.stat().st_size == 0 or rclone_config.stat().st_size == 0:
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    return password_file, rclone_config


def _version_text(executable: str, args: tuple[str, ...]) -> str:
    resolved = shutil.which(executable)
    if not resolved:
        raise GlobalPostgreSQLBackupError("tool_unavailable")
    try:
        result = subprocess.run(
            [resolved, *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
            env=_base_environment(),
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise GlobalPostgreSQLBackupError("tool_version_unverified") from None
    return result.stdout


def _first_version(value: str) -> tuple[int, int, int]:
    match = _VERSION_PATTERN.search(value)
    if match is None:
        raise GlobalPostgreSQLBackupError("tool_version_unverified")
    return tuple(int(item or 0) for item in match.groups())


def _validate_tool_versions(config: GlobalPostgreSQLBackupConfig) -> None:
    pg_dump_version = _first_version(_version_text(config.pg_dump_executable, ("--version",)))
    pg_restore_version = _first_version(_version_text(config.pg_restore_executable, ("--version",)))
    if (
        pg_dump_version[0] != PINNED_POSTGRESQL_MAJOR
        or pg_restore_version[0] != PINNED_POSTGRESQL_MAJOR
    ):
        raise GlobalPostgreSQLBackupError("tool_version_mismatch")
    _validate_restic_rclone_versions(config)


def _validate_restic_rclone_versions(config: GlobalPostgreSQLBackupConfig) -> None:
    restic_version = _first_version(_version_text(config.restic_executable, ("version",)))
    rclone_version = _first_version(_version_text(config.rclone_executable, ("version",)))
    if (
        ".".join(str(part) for part in restic_version) != PINNED_RESTIC_VERSION
        or ".".join(str(part) for part in rclone_version) != PINNED_RCLONE_VERSION
    ):
        raise GlobalPostgreSQLBackupError("tool_version_mismatch")


def _database_url_without_password(value: str) -> tuple[_DatabaseURL, _DatabaseURL]:
    try:
        parsed = urlsplit(value)
        drivername = parsed.scheme
        if not re.fullmatch(r"postgresql(?:\+[A-Za-z0-9_.-]+)?", drivername):
            raise ValueError
        username = unquote(parsed.username) if parsed.username is not None else None
        password = unquote(parsed.password) if parsed.password is not None else None
        host = parsed.hostname
        port = parsed.port
        database = unquote(parsed.path[1:]) if parsed.path.startswith("/") else ""
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        if parsed.fragment or (port is not None and not 1 <= port <= 65535):
            raise ValueError
        database_url = _DatabaseURL(
            drivername=drivername,
            username=username,
            password=password,
            host=host,
            port=port,
            database=database or None,
            query=query,
        )
    except (AttributeError, TypeError, UnicodeError, ValueError):
        raise GlobalPostgreSQLBackupError("database_configuration_invalid") from None
    if (
        database_url.get_backend_name() != "postgresql"
        or not database_url.database
        or not database_url.username
        or any(key not in _SAFE_LIBPQ_QUERY_KEYS for key in database_url.query)
    ):
        raise GlobalPostgreSQLBackupError("database_configuration_invalid")
    libpq_url = _DatabaseURL(
        drivername="postgresql",
        username=database_url.username,
        password=None,
        host=database_url.host,
        port=database_url.port,
        database=database_url.database,
        query=database_url.query,
    )
    # Rendering is safe after removing the password and rejecting unknown
    # query parameters, which could otherwise carry secret material.
    libpq_url.render_as_string(hide_password=False)
    return database_url, libpq_url


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


def _pgpass_line(database_url: _DatabaseURL) -> bytes:
    fields = (
        database_url.host or "*",
        str(database_url.port) if database_url.port is not None else "*",
        str(database_url.database or "*"),
        str(database_url.username or "*"),
        str(database_url.password),
    )
    if any("\n" in field or "\r" in field for field in fields):
        raise GlobalPostgreSQLBackupError("database_configuration_invalid")
    return ":".join(_pgpass_escape(field) for field in fields).encode("utf-8")


@contextmanager
def _temporary_pgpass(database_url: _DatabaseURL) -> Iterator[Path | None]:
    if database_url.password is None:
        yield None
        return
    if os.name != "posix":
        raise GlobalPostgreSQLBackupError("database_credentials_permissions_unverified")
    payload = _pgpass_line(database_url)
    descriptor = -1
    path: Path | None = None
    try:
        descriptor, filename = tempfile.mkstemp(prefix="pyp-global-backup-", suffix=".pgpass")
        path = Path(filename)
        if os.name == "posix":
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(payload)
            handle.flush()
    except OSError:
        if descriptor >= 0:
            os.close(descriptor)
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise GlobalPostgreSQLBackupError("database_configuration_invalid") from None
    try:
        yield path
    finally:
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                raise GlobalPostgreSQLBackupError("database_configuration_cleanup_failed") from None


def _base_environment() -> dict[str, str]:
    return {
        name: value
        for name, value in os.environ.items()
        if name
        in {
            "PATH",
            "HOME",
            "TMP",
            "TEMP",
            "TMPDIR",
            "LANG",
            "LC_ALL",
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "SYSTEMROOT",
            "WINDIR",
        }
    }


def _command_environment(
    password_file: Path,
    rclone_config: Path,
    *,
    pgpass_file: Path | None,
) -> tuple[dict[str, str], dict[str, str]]:
    base = _base_environment()
    restic_env = base.copy()
    restic_env["RESTIC_PASSWORD_FILE"] = str(password_file)
    restic_env["RCLONE_CONFIG"] = str(rclone_config)
    pg_env = base.copy()
    if pgpass_file is not None:
        pg_env["PGPASSFILE"] = str(pgpass_file)
    return pg_env, restic_env


def _validation_manifest_remote(repository: str) -> str:
    match = _REMOTE_PATTERN.fullmatch(repository)
    if match is None:
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    remote, repository_path = match.groups()
    return (
        f"{remote}:{repository_path}.control/"
        f"{VALIDATION_MANIFEST_FILENAME}"
    )


def _run_rclone_manifest_command(
    *,
    config: GlobalPostgreSQLBackupConfig,
    restic_environment: dict[str, str],
    command: str,
    payload: bytes | None = None,
) -> bytes:
    if (
        command not in {"cat", "rcat"}
        or (command == "cat" and payload is not None)
        or (command == "rcat" and payload is None)
    ):
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    if payload is not None and len(payload) > 4096:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    args = [
        shutil.which(config.rclone_executable) or config.rclone_executable,
        command,
    ]
    if command == "cat":
        # Bound memory use even if a remote object is unexpectedly large.
        args.extend(["--head", "4097"])
    args.append(_validation_manifest_remote(config.repository))
    process_options: dict[str, object] = {
        "stdout": subprocess.PIPE if command == "cat" else subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "env": restic_environment,
        "timeout": 60,
        "shell": False,
    }
    if payload is None:
        process_options["stdin"] = subprocess.DEVNULL
    else:
        process_options["input"] = payload
    try:
        result = subprocess.run(args, **process_options, check=False)
    except (OSError, subprocess.SubprocessError):
        raise GlobalPostgreSQLBackupError("validation_manifest_io_failed") from None
    if result.returncode != 0:
        raise GlobalPostgreSQLBackupError("validation_manifest_io_failed")
    return result.stdout if command == "cat" and isinstance(result.stdout, bytes) else b""


def _parse_validation_manifest(payload: bytes) -> dict[str, object]:
    if not isinstance(payload, bytes) or len(payload) > 4096:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_key")
            result[key] = value
        return result

    try:
        manifest = json.loads(payload, object_pairs_hook=reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid") from None
    required = {
        "version",
        "status",
        "snapshot_id",
        "archive_filename",
        "archive_size_bytes",
        "archive_sha256",
        "validated_at",
    }
    if (
        not isinstance(manifest, dict)
        or set(manifest) != required
        or type(manifest.get("version")) is not int
        or manifest["version"] != VALIDATION_MANIFEST_VERSION
        or manifest.get("status") != "validated"
        or not isinstance(manifest.get("snapshot_id"), str)
        or re.fullmatch(r"[0-9a-f]{8,64}", manifest["snapshot_id"]) is None
        or manifest.get("archive_filename") != ARCHIVE_FILENAME
        or type(manifest.get("archive_size_bytes")) is not int
        or manifest["archive_size_bytes"] <= 0
        or not isinstance(manifest.get("archive_sha256"), str)
        or re.fullmatch(r"[0-9a-f]{64}", manifest["archive_sha256"]) is None
        or not isinstance(manifest.get("validated_at"), str)
    ):
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    timestamp = manifest["validated_at"]
    try:
        parsed_timestamp = datetime.fromisoformat(
            f"{timestamp[:-1]}+00:00" if timestamp.endswith("Z") else timestamp
        )
    except ValueError:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid") from None
    if parsed_timestamp.tzinfo is None:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    return manifest


def _publish_validated_snapshot_manifest(
    *,
    config: GlobalPostgreSQLBackupConfig,
    restic_environment: dict[str, str],
    snapshot_id: str,
    archive_size_bytes: int,
    archive_sha256: str,
    validated_at: datetime | None = None,
) -> None:
    instant = validated_at or datetime.now(UTC)
    if instant.tzinfo is None:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    manifest = {
        "version": VALIDATION_MANIFEST_VERSION,
        "status": "validated",
        "snapshot_id": snapshot_id,
        "archive_filename": ARCHIVE_FILENAME,
        "archive_size_bytes": archive_size_bytes,
        "archive_sha256": archive_sha256,
        "validated_at": instant.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    }
    if (
        re.fullmatch(r"[0-9a-f]{8,64}", snapshot_id) is None
        or type(archive_size_bytes) is not int
        or archive_size_bytes <= 0
        or re.fullmatch(r"[0-9a-f]{64}", archive_sha256) is None
    ):
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    encoded = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )
    if len(encoded) > 4096:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")
    _run_rclone_manifest_command(
        config=config,
        restic_environment=restic_environment,
        command="rcat",
        payload=encoded,
    )
    if (
        _run_rclone_manifest_command(
            config=config,
            restic_environment=restic_environment,
            command="cat",
        )
        != encoded
    ):
        raise GlobalPostgreSQLBackupError("validation_manifest_readback_failed")


def _snapshot_id(stdout: bytes) -> str:
    try:
        messages = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise GlobalPostgreSQLBackupError("snapshot_create_failed") from None
    for message in reversed(messages):
        if not isinstance(message, dict):
            raise GlobalPostgreSQLBackupError("snapshot_create_failed")
        if message.get("message_type") == "summary":
            value = message.get("snapshot_id")
            if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{8,64}", value):
                return value
    raise GlobalPostgreSQLBackupError("snapshot_create_failed")


def _start(
    args: list[str],
    *,
    stdin: int | object = subprocess.DEVNULL,
    stdout: int | object = subprocess.DEVNULL,
    env: dict[str, str],
) -> subprocess.Popen[bytes]:
    try:
        return subprocess.Popen(
            args,
            stdin=stdin,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            env=env,
            shell=False,
        )
    except OSError:
        raise GlobalPostgreSQLBackupError("backup_execution_failed") from None


def create_global_postgresql_backup(
    database_url_value: str,
    config: GlobalPostgreSQLBackupConfig,
) -> GlobalPostgreSQLBackupReceipt:
    """Create and read back one encrypted PostgreSQL dump snapshot.

    This operation never initializes or prunes the repository. The snapshot is
    only reported as verified after the decrypted readback hash matches the
    streamed dump and `pg_restore --list` accepts the archive.
    """

    password_file, rclone_config = _validate_config(config)
    _validate_tool_versions(config)
    database_url, libpq_url = _database_url_without_password(database_url_value)
    libpq_connection = libpq_url.render_as_string(hide_password=False)

    with _temporary_pgpass(database_url) as pgpass_file:
        pg_env, restic_env = _command_environment(
            password_file,
            rclone_config,
            pgpass_file=pgpass_file,
        )
        restic = _start(
            [
                shutil.which(config.restic_executable) or config.restic_executable,
                "-r",
                config.repository,
                "backup",
                "--json",
                "--stdin",
                "--stdin-filename",
                ARCHIVE_FILENAME,
                "--tag",
                SNAPSHOT_TAG,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=restic_env,
        )
        try:
            dump = _start(
                [
                    shutil.which(config.pg_dump_executable) or config.pg_dump_executable,
                    "--format=custom",
                    "--no-password",
                    "--dbname",
                    libpq_connection,
                ],
                stdout=subprocess.PIPE,
                env=pg_env,
            )
        except GlobalPostgreSQLBackupError:
            if restic.poll() is None:
                restic.terminate()
            restic.wait()
            raise
        if dump.stdout is None or restic.stdin is None or restic.stdout is None:
            raise GlobalPostgreSQLBackupError("backup_execution_failed")

        dump_digest = hashlib.sha256()
        dump_size = 0
        try:
            while chunk := dump.stdout.read(1024 * 1024):
                dump_digest.update(chunk)
                dump_size += len(chunk)
                restic.stdin.write(chunk)
            restic.stdin.close()
            dump.stdout.close()
            restic_output = restic.stdout.read()
            restic.stdout.close()
            dump_status = dump.wait()
            restic_status = restic.wait()
        except (BrokenPipeError, OSError):
            for process in (dump, restic):
                if process.poll() is None:
                    process.terminate()
            for process in (dump, restic):
                process.wait()
            raise GlobalPostgreSQLBackupError("backup_execution_failed") from None

        if dump_status != 0:
            raise GlobalPostgreSQLBackupError("pg_dump_failed")
        if restic_status != 0 or dump_size == 0:
            raise GlobalPostgreSQLBackupError("snapshot_create_failed")
        snapshot_id = _snapshot_id(restic_output)

        restored_hash, restored_size, restore_status = _readback_archive(
            config=config,
            restic_env=restic_env,
            snapshot_id=snapshot_id,
        )
        if (
            restore_status != 0
            or restored_size != dump_size
            or restored_hash != dump_digest.hexdigest()
        ):
            raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
        _publish_validated_snapshot_manifest(
            config=config,
            restic_environment=restic_env,
            snapshot_id=snapshot_id,
            archive_size_bytes=dump_size,
            archive_sha256=dump_digest.hexdigest(),
        )

    return GlobalPostgreSQLBackupReceipt(
        snapshot_id=snapshot_id,
        dump_size_bytes=dump_size,
        verified=True,
    )


def _readback_archive(
    *,
    config: GlobalPostgreSQLBackupConfig,
    restic_env: dict[str, str],
    snapshot_id: str,
    pg_restore_command_prefix: tuple[str, ...] = (),
) -> tuple[str, int, int]:
    restic_dump = _start(
        [
            shutil.which(config.restic_executable) or config.restic_executable,
            "-r",
            config.repository,
            "dump",
            snapshot_id,
            ARCHIVE_FILENAME,
        ],
        stdout=subprocess.PIPE,
        env=restic_env,
    )
    restore_env = _base_environment()
    try:
        if pg_restore_command_prefix:
            pg_restore_command = [
                *pg_restore_command_prefix,
                config.pg_restore_executable,
                "--list",
            ]
        else:
            pg_restore_command = [
                shutil.which(config.pg_restore_executable) or config.pg_restore_executable,
                "--list",
            ]
        pg_restore = _start(
            pg_restore_command,
            stdin=subprocess.PIPE,
            env=restore_env,
        )
    except GlobalPostgreSQLBackupError:
        if restic_dump.poll() is None:
            restic_dump.terminate()
        restic_dump.wait()
        raise
    if restic_dump.stdout is None or pg_restore.stdin is None:
        raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
    digest = hashlib.sha256()
    size = 0
    list_consumer_open = True
    try:
        while chunk := restic_dump.stdout.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
            if list_consumer_open:
                try:
                    pg_restore.stdin.write(chunk)
                except BrokenPipeError:
                    # --list may finish after the TOC. Drain the complete Restic
                    # stream before waiting; its hash still covers every byte.
                    list_consumer_open = False
        try:
            pg_restore.stdin.close()
        except BrokenPipeError:
            pass  # The consumer's exit status remains mandatory below.
        restic_dump.stdout.close()
        restic_status = restic_dump.wait()
        restore_status = pg_restore.wait()
    except (BrokenPipeError, OSError):
        for process in (restic_dump, pg_restore):
            if process.poll() is None:
                process.terminate()
        for process in (restic_dump, pg_restore):
            process.wait()
        raise GlobalPostgreSQLBackupError("snapshot_readback_failed") from None
    if restic_status != 0:
        raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
    return digest.hexdigest(), size, restore_status


def _parse_restic_snapshots(stdout: str) -> list[_ResticSnapshot]:
    try:
        payload = json.loads(stdout)
    except (TypeError, json.JSONDecodeError):
        raise GlobalPostgreSQLBackupError("retention_inventory_invalid") from None
    if not isinstance(payload, list):
        raise GlobalPostgreSQLBackupError("retention_inventory_invalid")

    snapshots: list[_ResticSnapshot] = []
    seen_ids: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            raise GlobalPostgreSQLBackupError("retention_inventory_invalid")
        snapshot_id = item.get("id")
        timestamp = item.get("time")
        tags = item.get("tags")
        if (
            not isinstance(snapshot_id, str)
            or not re.fullmatch(r"[0-9a-f]{64}", snapshot_id)
            or snapshot_id in seen_ids
            or not isinstance(timestamp, str)
            or not isinstance(tags, list)
            or any(not isinstance(tag, str) for tag in tags)
        ):
            raise GlobalPostgreSQLBackupError("retention_inventory_invalid")
        try:
            normalized_timestamp = (
                f"{timestamp[:-1]}+00:00" if timestamp.endswith("Z") else timestamp
            )
            fractional = re.fullmatch(
                r"(.+T\d{2}:\d{2}:\d{2})\.(\d+)([+-]\d{2}:\d{2})", normalized_timestamp,
            )
            if fractional is not None:
                # Go emits RFC3339Nano; Python 3.10 accepts only 3 or 6 fractional digits.
                micros = fractional.group(2)[:6].ljust(6, "0")
                normalized_timestamp = f"{fractional.group(1)}.{micros}{fractional.group(3)}"
            created_at = datetime.fromisoformat(normalized_timestamp)
        except ValueError:
            raise GlobalPostgreSQLBackupError("retention_inventory_invalid") from None
        if created_at.tzinfo is None:
            raise GlobalPostgreSQLBackupError("retention_inventory_invalid")
        seen_ids.add(snapshot_id)
        snapshots.append(
            _ResticSnapshot(
                snapshot_id=snapshot_id,
                created_at=created_at.astimezone(UTC),
                tags=tuple(tags),
            )
        )
    return snapshots


def _restic_snapshot_inventory(
    *, config: GlobalPostgreSQLBackupConfig, restic_environment: dict[str, str]
) -> list[_ResticSnapshot]:
    executable = shutil.which(config.restic_executable) or config.restic_executable
    try:
        result = subprocess.run(
            [executable, "-r", config.repository, "snapshots", "--json"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=restic_environment,
            check=False,
            text=True,
            encoding="utf-8",
            errors="strict",
            shell=False,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise GlobalPostgreSQLBackupError("retention_inventory_failed") from None
    if result.returncode != 0:
        raise GlobalPostgreSQLBackupError("retention_inventory_failed")
    return _parse_restic_snapshots(result.stdout)


def _target_snapshot(snapshots: list[_ResticSnapshot], snapshot_id: str) -> _ResticSnapshot:
    if not re.fullmatch(r"[0-9a-f]{8,64}", snapshot_id):
        raise GlobalPostgreSQLBackupError("retention_target_invalid")
    matches = [item for item in snapshots if item.snapshot_id.startswith(snapshot_id)]
    if len(matches) != 1 or matches[0].tags != (SNAPSHOT_TAG,):
        raise GlobalPostgreSQLBackupError("retention_target_unverified")
    return matches[0]


def _run_restic_retention_command(
    *,
    config: GlobalPostgreSQLBackupConfig,
    restic_environment: dict[str, str],
    args: list[str],
    error_code: str,
) -> None:
    executable = shutil.which(config.restic_executable) or config.restic_executable
    try:
        result = subprocess.run(
            [executable, "-r", config.repository, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=restic_environment,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise GlobalPostgreSQLBackupError(error_code) from None
    if result.returncode != 0:
        raise GlobalPostgreSQLBackupError(error_code)


def resolve_latest_validated_global_postgresql_snapshot(
    config: GlobalPostgreSQLBackupConfig,
    *,
    pg_restore_command_prefix: tuple[str, ...] = (),
    expected_snapshot_id: str = "",
) -> GlobalPostgreSQLValidatedSnapshot:
    """Resolve and revalidate the newest snapshot without consulting the app DB."""
    if expected_snapshot_id and not re.fullmatch(r"[0-9a-f]{64}", expected_snapshot_id):
        raise GlobalPostgreSQLBackupError("expected_snapshot_id_invalid")
    password_file, rclone_config = _validate_config(config)
    if pg_restore_command_prefix:
        _validate_restic_rclone_versions(config)
        _validate_pg_restore_command(config, pg_restore_command_prefix)
    else:
        _validate_tool_versions(config)
    _, restic_environment = _command_environment(
        password_file,
        rclone_config,
        pgpass_file=None,
    )
    inventory = _restic_snapshot_inventory(
        config=config,
        restic_environment=restic_environment,
    )
    if not inventory:
        raise GlobalPostgreSQLBackupError("snapshot_unavailable")
    if any(item.tags != (SNAPSHOT_TAG,) for item in inventory):
        raise GlobalPostgreSQLBackupError("snapshot_inventory_ambiguous")
    latest_time = max(item.created_at for item in inventory)
    latest_items = [item for item in inventory if item.created_at == latest_time]
    if len(latest_items) != 1:
        raise GlobalPostgreSQLBackupError("snapshot_selection_ambiguous")
    target = latest_items[0]
    if expected_snapshot_id and target.snapshot_id != expected_snapshot_id:
        raise GlobalPostgreSQLBackupError("expected_snapshot_changed")

    marker_payload = _run_rclone_manifest_command(
        config=config,
        restic_environment=restic_environment,
        command="cat",
    )
    manifest = _parse_validation_manifest(marker_payload)
    if manifest["snapshot_id"] != target.snapshot_id:
        raise GlobalPostgreSQLBackupError("latest_snapshot_not_validated")
    try:
        validated_at = datetime.fromisoformat(
            f"{manifest['validated_at'][:-1]}+00:00"
            if str(manifest["validated_at"]).endswith("Z")
            else str(manifest["validated_at"])
        ).astimezone(UTC)
    except (TypeError, ValueError):
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid") from None
    if validated_at < target.created_at:
        raise GlobalPostgreSQLBackupError("validation_manifest_invalid")

    _run_restic_retention_command(
        config=config,
        restic_environment=restic_environment,
        args=["check"],
        error_code="snapshot_check_failed",
    )
    actual_sha256, actual_size, restore_status = _readback_archive(
        config=config,
        restic_env=restic_environment,
        snapshot_id=target.snapshot_id,
        pg_restore_command_prefix=pg_restore_command_prefix,
    )
    if (
        restore_status != 0
        or actual_size != manifest["archive_size_bytes"]
        or actual_sha256 != manifest["archive_sha256"]
    ):
        raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
    return GlobalPostgreSQLValidatedSnapshot(
        snapshot_id=target.snapshot_id,
        created_at=target.created_at,
        archive_size_bytes=actual_size,
        archive_sha256=actual_sha256,
        validated_at=validated_at,
    )


def _validate_pg_restore_command(
    config: GlobalPostgreSQLBackupConfig,
    command_prefix: tuple[str, ...],
) -> None:
    try:
        result = subprocess.run(
            [*command_prefix, config.pg_restore_executable, "--version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_base_environment(),
            check=False,
            text=True,
            encoding="utf-8",
            errors="strict",
            timeout=30,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise GlobalPostgreSQLBackupError("tool_version_unverified") from None
    if result.returncode != 0:
        raise GlobalPostgreSQLBackupError("tool_version_unverified")
    if _first_version(result.stdout)[0] != PINNED_POSTGRESQL_MAJOR:
        raise GlobalPostgreSQLBackupError("tool_version_mismatch")


def apply_global_postgresql_backup_retention(
    config: GlobalPostgreSQLBackupConfig, snapshot_id: str
) -> GlobalPostgreSQLBackupRetentionReceipt:
    """Keep only the verified newest global PostgreSQL snapshot in its repo."""
    password_file, rclone_config = _validate_config(config)
    _validate_restic_rclone_versions(config)
    _, restic_environment = _command_environment(password_file, rclone_config, pgpass_file=None)
    inventory = _restic_snapshot_inventory(config=config, restic_environment=restic_environment)
    if any(item.tags != (SNAPSHOT_TAG,) for item in inventory):
        raise GlobalPostgreSQLBackupError("retention_scope_ambiguous")

    target = _target_snapshot(inventory, snapshot_id)
    older = [item for item in inventory if item.snapshot_id != target.snapshot_id]
    if any(target.created_at <= item.created_at for item in older):
        raise GlobalPostgreSQLBackupError("retention_target_not_latest")

    if older:
        _run_restic_retention_command(
            config=config,
            restic_environment=restic_environment,
            args=["forget", *(item.snapshot_id for item in older)],
            error_code="retention_forget_failed",
        )
        after_forget = _restic_snapshot_inventory(
            config=config, restic_environment=restic_environment
        )
        if len(after_forget) != 1 or _target_snapshot(after_forget, snapshot_id) != target:
            raise GlobalPostgreSQLBackupError("retention_forget_unverified")
        _run_restic_retention_command(
            config=config,
            restic_environment=restic_environment,
            args=["prune"],
            error_code="retention_prune_failed",
        )

    final_inventory = _restic_snapshot_inventory(
        config=config, restic_environment=restic_environment
    )
    if len(final_inventory) != 1 or _target_snapshot(final_inventory, snapshot_id) != target:
        raise GlobalPostgreSQLBackupError("retention_result_unverified")
    return GlobalPostgreSQLBackupRetentionReceipt(
        snapshot_id=target.snapshot_id,
        removed_snapshot_count=len(older),
    )


def global_postgresql_backup_snapshot_is_present(
    config: GlobalPostgreSQLBackupConfig, snapshot_id: str
) -> bool:
    """Confirm a target remains a tagged snapshot after a retention failure."""
    try:
        password_file, rclone_config = _validate_config(config)
        _validate_restic_rclone_versions(config)
        _, restic_environment = _command_environment(password_file, rclone_config, pgpass_file=None)
        inventory = _restic_snapshot_inventory(config=config, restic_environment=restic_environment)
        _target_snapshot(inventory, snapshot_id)
    except GlobalPostgreSQLBackupError:
        return False
    return True


def verify_global_postgresql_backup_snapshot(
    config: GlobalPostgreSQLBackupConfig,
    snapshot_id: str,
    expected_size_bytes: int,
) -> GlobalPostgreSQLBackupReceipt:
    """Read back and parse the latest encrypted archive without changing retention."""
    if type(expected_size_bytes) is not int or expected_size_bytes <= 0:
        raise GlobalPostgreSQLBackupError("backup_receipt_invalid")

    password_file, rclone_config = _validate_config(config)
    _validate_tool_versions(config)
    _, restic_environment = _command_environment(
        password_file,
        rclone_config,
        pgpass_file=None,
    )
    inventory = _restic_snapshot_inventory(
        config=config,
        restic_environment=restic_environment,
    )
    target = _target_snapshot(inventory, snapshot_id)
    _digest, size, restore_status = _readback_archive(
        config=config,
        restic_env=restic_environment,
        snapshot_id=target.snapshot_id,
    )
    if restore_status != 0 or size != expected_size_bytes:
        raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
    return GlobalPostgreSQLBackupReceipt(
        snapshot_id=target.snapshot_id,
        dump_size_bytes=size,
        verified=True,
    )
