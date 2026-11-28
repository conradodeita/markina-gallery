"""Restore the newest validated global PostgreSQL snapshot in an isolated target.

This entry point is intended only for a manually dispatched, protected GitHub
Actions workflow. It accepts no repository, snapshot, target, or path arguments.
"""
from __future__ import annotations

import argparse
import bz2
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import global_postgresql_backup as backup

POSTGRES_IMAGE = (
    "postgres@sha256:266d3c257594e195b309ae9d1805e54c788f1d7b375f56bf6c367aac6c917e7b"
)
POSTGRES_VERSION = (17, 11)
DOCKER_LOCAL_SOCKET = "unix:///var/run/docker.sock"
RESTORE_LABEL_PREFIX = "io.pickyourpic.global-postgresql-restore"
TEMP_PREFIX = "pyp-global-postgresql-restore"
TEMP_MARKER = ".pyp-restore-owner"
TEMP_FILES: tuple[str, ...] = ()
TEMP_TOOL_DIR = "tools"
TEMP_MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
TEMPFS_SPEC = "/var/lib/postgresql/data:rw,noexec,nosuid,size=2g"
SAFE_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SAFE_SCHEMA_HEAD = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class RestoreError(RuntimeError):
    """A sanitized, static failure code for isolated restore operations."""

    def __init__(self, code: str) -> None:
        if not SAFE_CODE.fullmatch(code):
            code = "restore_failed"
        self.code = code
        super().__init__(code)


def _execution_identity(run_id: object, attempt: object) -> tuple[str, str]:
    run = str(run_id or "")
    number = str(attempt or "")
    if not re.fullmatch(r"[1-9][0-9]{0,19}", run):
        raise RestoreError("restore_execution_identity_invalid")
    if not re.fullmatch(r"[1-9][0-9]{0,3}", number):
        raise RestoreError("restore_execution_identity_invalid")
    return run, number


def _runner_temp(environ: dict[str, str]) -> Path:
    value = environ.get("RUNNER_TEMP")
    if not value:
        raise RestoreError("restore_temp_unavailable")
    try:
        root = Path(value).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise RestoreError("restore_temp_unavailable") from None
    if not root.is_dir():
        raise RestoreError("restore_temp_unavailable")
    return root


def _temp_workspace(environ: dict[str, str], run_id: str, attempt: str) -> Path:
    root = _runner_temp(environ)
    target = root / f"{TEMP_PREFIX}-{run_id}-{attempt}"
    if target.parent != root or target.exists() or target.is_symlink():
        raise RestoreError("restore_temp_identity_conflict")
    created = False
    descriptor: int | None = None
    try:
        target.mkdir(mode=0o700)
        created = True
        if os.name == "posix":
            target.chmod(0o700)
        descriptor = os.open(
            target / TEMP_MARKER,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        handle = os.fdopen(descriptor, "w", encoding="ascii")
        descriptor = None
        with handle:
            handle.write(f"run={run_id}\nattempt={attempt}\n")
    except OSError:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        try:
            if created and target.parent == root and target.is_dir() and not target.is_symlink():
                children = list(target.iterdir())
                if not children:
                    target.rmdir()
                elif len(children) == 1 and children[0].name == TEMP_MARKER and not children[0].is_symlink():
                    children[0].unlink()
                    target.rmdir()
        except OSError:
            pass
        raise RestoreError("restore_temp_unavailable") from None
    return target


def _cleanup_temp_workspace(environ: dict[str, str], run_id: str, attempt: str) -> None:
    root = _runner_temp(environ)
    target = root / f"{TEMP_PREFIX}-{run_id}-{attempt}"
    if not target.exists() and not target.is_symlink():
        return
    try:
        target.lstat()
        if not target.is_dir() or target.is_symlink() or target.parent != root:
            raise RestoreError("restore_cleanup_unverified")
        marker = target / TEMP_MARKER
        if marker.is_symlink() or not marker.is_file():
            raise RestoreError("restore_cleanup_unverified")
        if marker.read_text(encoding="ascii") != f"run={run_id}\nattempt={attempt}\n":
            raise RestoreError("restore_cleanup_unverified")
        allowed = {TEMP_MARKER, *TEMP_FILES, TEMP_TOOL_DIR}
        children = {entry.name for entry in target.iterdir()}
        if not children.issubset(allowed):
            raise RestoreError("restore_cleanup_unverified")
        for name in TEMP_FILES:
            item = target / name
            if item.is_symlink():
                raise RestoreError("restore_cleanup_unverified")
            if item.exists():
                if not item.is_file():
                    raise RestoreError("restore_cleanup_unverified")
                item.unlink()
        tool_dir = target / TEMP_TOOL_DIR
        if tool_dir.is_symlink():
            raise RestoreError("restore_cleanup_unverified")
        if tool_dir.exists():
            if not tool_dir.is_dir():
                raise RestoreError("restore_cleanup_unverified")
            shutil.rmtree(tool_dir)
        marker.unlink()
        target.rmdir()
        if target.exists():
            raise RestoreError("restore_cleanup_unverified")
    except RestoreError:
        raise
    except (OSError, UnicodeError, RuntimeError, ValueError):
        raise RestoreError("restore_cleanup_unverified") from None


def _read_tool_lock() -> dict[str, str]:
    path = BACKEND / "backup-tools.lock"
    required = {
        "RESTIC_VERSION",
        "RESTIC_RELEASE_BASE",
        "RESTIC_LINUX_AMD64_ASSET",
        "RESTIC_LINUX_AMD64_SHA256",
        "RESTIC_LINUX_ARM64_ASSET",
        "RESTIC_LINUX_ARM64_SHA256",
        "RCLONE_VERSION",
        "RCLONE_RELEASE_BASE",
        "RCLONE_LINUX_AMD64_ASSET",
        "RCLONE_LINUX_AMD64_SHA256",
        "RCLONE_LINUX_ARM64_ASSET",
        "RCLONE_LINUX_ARM64_SHA256",
    }
    values: dict[str, str] = {}
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = raw.partition("=")
            if separator and key in required:
                if key in values:
                    raise RestoreError("restore_tool_pin_invalid")
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] == '"':
                    value = value[1:-1]
                values[key] = value
    except (OSError, UnicodeError):
        raise RestoreError("restore_tool_pin_unavailable") from None
    if set(values) != required:
        raise RestoreError("restore_tool_pin_invalid")
    if values["RESTIC_VERSION"] != backup.PINNED_RESTIC_VERSION:
        raise RestoreError("restore_tool_pin_invalid")
    if values["RCLONE_VERSION"] != backup.PINNED_RCLONE_VERSION:
        raise RestoreError("restore_tool_pin_invalid")
    if values["RESTIC_RELEASE_BASE"] != (
        f"https://github.com/restic/restic/releases/download/v{backup.PINNED_RESTIC_VERSION}"
    ):
        raise RestoreError("restore_tool_pin_invalid")
    if values["RCLONE_RELEASE_BASE"] != (
        f"https://github.com/rclone/rclone/releases/download/v{backup.PINNED_RCLONE_VERSION}"
    ):
        raise RestoreError("restore_tool_pin_invalid")
    for key, value in values.items():
        if key.endswith("SHA256") and not HEX64.fullmatch(value):
            raise RestoreError("restore_tool_pin_invalid")
    return values


def _download_checked(url: str, path: Path, expected_sha256: str) -> None:
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(url, timeout=30) as response, path.open("xb") as output:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > TEMP_MAX_DOWNLOAD_BYTES:
                    raise RestoreError("restore_tool_archive_invalid")
                digest.update(chunk)
                output.write(chunk)
    except RestoreError:
        raise
    except (OSError, urllib.error.URLError, TimeoutError):
        raise RestoreError("restore_tool_download_failed") from None
    if size == 0 or digest.hexdigest() != expected_sha256:
        path.unlink(missing_ok=True)
        raise RestoreError("restore_tool_checksum_mismatch")


def _linux_architecture() -> str:
    if sys.platform != "linux":
        raise RestoreError("restore_runtime_unsupported")
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        return "AMD64"
    if machine in {"aarch64", "arm64"}:
        return "ARM64"
    raise RestoreError("restore_runtime_unsupported")


def _install_restore_tools(directory: Path) -> tuple[Path, Path]:
    pins = _read_tool_lock()
    architecture = _linux_architecture()
    restic_asset = pins[f"RESTIC_LINUX_{architecture}_ASSET"]
    rclone_asset = pins[f"RCLONE_LINUX_{architecture}_ASSET"]
    if not re.fullmatch(r"restic_[0-9.]+_linux_(amd64|arm64)\.bz2", restic_asset):
        raise RestoreError("restore_tool_pin_invalid")
    if not re.fullmatch(r"rclone-v[0-9.]+-linux-(amd64|arm64)\.zip", rclone_asset):
        raise RestoreError("restore_tool_pin_invalid")
    tools_dir = directory / TEMP_TOOL_DIR
    try:
        tools_dir.mkdir(mode=0o700)
    except OSError:
        raise RestoreError("restore_tool_install_failed") from None
    restic_archive = tools_dir / restic_asset
    rclone_archive = tools_dir / rclone_asset
    restic_path = tools_dir / "restic"
    rclone_path = tools_dir / "rclone"
    _download_checked(
        f"{pins['RESTIC_RELEASE_BASE']}/{restic_asset}",
        restic_archive,
        pins[f"RESTIC_LINUX_{architecture}_SHA256"],
    )
    _download_checked(
        f"{pins['RCLONE_RELEASE_BASE']}/{rclone_asset}",
        rclone_archive,
        pins[f"RCLONE_LINUX_{architecture}_SHA256"],
    )
    try:
        with bz2.open(restic_archive, "rb") as source, restic_path.open("xb") as target:
            while chunk := source.read(1024 * 1024):
                if target.tell() + len(chunk) > TEMP_MAX_DOWNLOAD_BYTES:
                    raise RestoreError("restore_tool_archive_invalid")
                target.write(chunk)
        with zipfile.ZipFile(rclone_archive) as archive:
            members = [
                info
                for info in archive.infolist()
                if Path(info.filename).name == "rclone" and not info.is_dir()
            ]
            if len(members) != 1 or members[0].file_size > TEMP_MAX_DOWNLOAD_BYTES:
                raise RestoreError("restore_tool_archive_invalid")
            if archive.testzip() is not None:
                raise RestoreError("restore_tool_archive_invalid")
            with archive.open(members[0]) as source, rclone_path.open("xb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        if restic_path.stat().st_size == 0 or rclone_path.stat().st_size == 0:
            raise RestoreError("restore_tool_archive_invalid")
        restic_path.chmod(0o700)
        rclone_path.chmod(0o700)
    except RestoreError:
        raise
    except (OSError, EOFError, ValueError, zipfile.BadZipFile, RuntimeError):
        raise RestoreError("restore_tool_archive_invalid") from None
    finally:
        restic_archive.unlink(missing_ok=True)
        rclone_archive.unlink(missing_ok=True)
    return restic_path, rclone_path


def _docker(args: list[str], *, timeout: int = 60) -> SimpleNamespace:
    try:
        result = subprocess.run(
            _docker_command(args),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=timeout,
            env=_docker_environment(),
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise RestoreError("restore_docker_unavailable") from None
    if result.returncode != 0:
        raise RestoreError("restore_docker_command_failed")
    return SimpleNamespace(returncode=0, stdout=result.stdout)


def _docker_command(args: list[str]) -> list[str]:
    return ["docker", "--host", DOCKER_LOCAL_SOCKET, *args]


def _docker_environment() -> dict[str, str]:
    environment = backup._base_environment()
    environment.pop("DOCKER_CONTEXT", None)
    environment.pop("DOCKER_HOST", None)
    return environment


def _docker_text(args: list[str], *, timeout: int = 60) -> str:
    result = _docker(args, timeout=timeout)
    try:
        return result.stdout.decode("ascii").strip()
    except (AttributeError, UnicodeDecodeError):
        raise RestoreError("restore_docker_output_invalid") from None


def _label_filters(run_id: str, attempt: str) -> list[str]:
    return [
        "--filter",
        f"label={RESTORE_LABEL_PREFIX}.run_id={run_id}",
        "--filter",
        f"label={RESTORE_LABEL_PREFIX}.attempt={attempt}",
    ]


def _owned_container_ids(run_id: str, attempt: str) -> list[str]:
    output = _docker_text(["container", "ls", "--all", "--quiet", *_label_filters(run_id, attempt)])
    ids = [line for line in output.splitlines() if line]
    if any(not HEX64.fullmatch(item) for item in ids) or len(ids) > 1:
        raise RestoreError("restore_container_identity_ambiguous")
    return ids


def _ensure_postgres_image() -> str:
    try:
        output = _docker_text(
            ["image", "inspect", "--format", "{{.Id}}|{{json .RepoDigests}}", POSTGRES_IMAGE]
        )
    except RestoreError:
        _docker(["pull", "--quiet", POSTGRES_IMAGE], timeout=300)
        output = _docker_text(
            ["image", "inspect", "--format", "{{.Id}}|{{json .RepoDigests}}", POSTGRES_IMAGE]
        )
    try:
        image_id, digests_json = output.split("|", maxsplit=1)
        digests = json.loads(digests_json)
    except (ValueError, json.JSONDecodeError):
        raise RestoreError("restore_image_unverified") from None
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise RestoreError("restore_image_unverified")
    if not isinstance(digests, list) or POSTGRES_IMAGE not in digests:
        raise RestoreError("restore_image_unverified")
    return image_id


def _create_isolated_postgres(
    run_id: str,
    attempt: str,
    image_id: str,
) -> str:
    if _owned_container_ids(run_id, attempt):
        raise RestoreError("restore_container_identity_conflict")
    name = f"pyp-global-pg-restore-{run_id}-{attempt}"
    labels = [
        "--label",
        f"{RESTORE_LABEL_PREFIX}.run_id={run_id}",
        "--label",
        f"{RESTORE_LABEL_PREFIX}.attempt={attempt}",
    ]
    result = _docker(
        [
            "run",
            "--detach",
            "--pull=never",
            "--name",
            name,
            *labels,
            "--network",
            "none",
            "--tmpfs",
            TEMPFS_SPEC,
            "--memory=768m",
            "--cpus=1",
            "--shm-size=64m",
            "--env",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            POSTGRES_IMAGE,
            "postgres",
            "-c",
            "listen_addresses=",
            "-c",
            "unix_socket_directories=/var/run/postgresql",
        ],
        timeout=120,
    )
    try:
        container_id = result.stdout.decode("ascii").strip()
    except (AttributeError, UnicodeDecodeError):
        raise RestoreError("restore_container_create_unverified") from None
    if not HEX64.fullmatch(container_id):
        raise RestoreError("restore_container_create_unverified")
    observed = _owned_container_ids(run_id, attempt)
    if observed != [container_id]:
        raise RestoreError("restore_container_identity_unverified")
    _verify_isolated_container(container_id, run_id, attempt, image_id)
    return container_id


def _verify_isolated_container(
    container_id: str,
    run_id: str,
    attempt: str,
    image_id: str,
) -> None:
    template = (
        "{{.Image}}|{{.HostConfig.NetworkMode}}|{{json .HostConfig.PortBindings}}|"
        "{{json .HostConfig.Tmpfs}}|{{json .Mounts}}|{{json .Config.Labels}}|{{.State.Running}}"
    )
    output = _docker_text(
        ["inspect", "--format", template, container_id]
    )
    try:
        image, network, ports_json, tmpfs_json, mounts_json, labels_json, running = output.split(
            "|", maxsplit=6
        )
        ports = json.loads(ports_json) if ports_json != "<nil>" else None
        tmpfs = json.loads(tmpfs_json)
        mounts = json.loads(mounts_json)
        labels = json.loads(labels_json)
    except (ValueError, json.JSONDecodeError):
        raise RestoreError("restore_container_inspection_invalid") from None
    if (
        image != image_id
        or network != "none"
        or ports not in (None, {})
        or tmpfs != {"/var/lib/postgresql/data": TEMPFS_SPEC.split(":", maxsplit=1)[1]}
        or mounts != []
        or not isinstance(labels, dict)
        or labels.get(f"{RESTORE_LABEL_PREFIX}.run_id") != run_id
        or labels.get(f"{RESTORE_LABEL_PREFIX}.attempt") != attempt
        or running != "true"
    ):
        raise RestoreError("restore_container_isolation_unverified")


def _verify_container_identity_for_cleanup(
    container_id: str,
    run_id: str,
    attempt: str,
) -> None:
    expected_name = f"/pyp-global-pg-restore-{run_id}-{attempt}"
    template = (
        "{{.Name}}|{{.Config.Image}}|{{.HostConfig.NetworkMode}}|"
        "{{json .HostConfig.PortBindings}}|{{json .HostConfig.Tmpfs}}|"
        "{{json .Mounts}}|{{json .Config.Labels}}"
    )
    output = _docker_text(["inspect", "--format", template, container_id])
    try:
        name, image, network, ports_json, tmpfs_json, mounts_json, labels_json = output.split(
            "|", maxsplit=6
        )
        ports = json.loads(ports_json) if ports_json != "<nil>" else None
        tmpfs = json.loads(tmpfs_json)
        mounts = json.loads(mounts_json)
        labels = json.loads(labels_json)
    except (ValueError, json.JSONDecodeError):
        raise RestoreError("restore_cleanup_identity_unverified") from None
    if (
        name != expected_name
        or image != POSTGRES_IMAGE
        or network != "none"
        or ports not in (None, {})
        or tmpfs != {"/var/lib/postgresql/data": TEMPFS_SPEC.split(":", maxsplit=1)[1]}
        or mounts != []
        or not isinstance(labels, dict)
        or labels.get(f"{RESTORE_LABEL_PREFIX}.run_id") != run_id
        or labels.get(f"{RESTORE_LABEL_PREFIX}.attempt") != attempt
    ):
        raise RestoreError("restore_cleanup_identity_unverified")


def _wait_for_postgres(container_id: str) -> str:
    for _ in range(90):
        try:
            ready = subprocess.run(
                _docker_command(
                    ["exec", container_id, "pg_isready", "-h", "/var/run/postgresql", "-U", "postgres"]
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=_docker_environment(),
                check=False,
                timeout=10,
                shell=False,
            )
        except (OSError, subprocess.SubprocessError):
            raise RestoreError("restore_postgres_not_ready") from None
        if ready.returncode == 0:
            version = _docker_text(_docker_command(["exec", container_id, "postgres", "--version"]))
            found = backup._VERSION_PATTERN.search(version)
            if found is None:
                raise RestoreError("restore_postgres_version_unverified")
            actual = tuple(int(part or 0) for part in found.groups())
            if actual[:2] != POSTGRES_VERSION:
                raise RestoreError("restore_postgres_version_mismatch")
            return f"{actual[0]}.{actual[1]}.{actual[2]}"
        time.sleep(1)
    raise RestoreError("restore_postgres_not_ready")


def _stream_archive_to_postgres(
    *,
    config: backup.GlobalPostgreSQLBackupConfig,
    restic_environment: dict[str, str],
    snapshot_id: str,
    container_id: str,
) -> None:
    restic_command = [
        config.restic_executable,
        "-r",
        config.repository,
        "dump",
        snapshot_id,
        backup.ARCHIVE_FILENAME,
    ]
    restore_command = [
        *_docker_command([]),
        "exec",
        "--interactive",
        "--user",
        "postgres",
        container_id,
        "pg_restore",
        "--exit-on-error",
        "--no-owner",
        "--no-privileges",
        "--dbname=postgres",
    ]
    try:
        restic_process = subprocess.Popen(
            restic_command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=restic_environment,
            shell=False,
        )
    except OSError:
        raise RestoreError("restore_snapshot_stream_failed") from None
    if restic_process.stdout is None:
        restic_process.terminate()
        restic_process.wait()
        raise RestoreError("restore_snapshot_stream_failed")
    try:
        restore_process = subprocess.Popen(
            restore_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_docker_environment(),
            shell=False,
        )
    except OSError:
        restic_process.terminate()
        restic_process.wait()
        raise RestoreError("restore_target_command_failed") from None
    if restore_process.stdin is None:
        restic_process.terminate()
        restore_process.terminate()
        restic_process.wait()
        restore_process.wait()
        raise RestoreError("restore_target_command_failed")

    transfer_error: list[bool] = []

    def transfer() -> None:
        try:
            while chunk := restic_process.stdout.read(1024 * 1024):
                restore_process.stdin.write(chunk)
            restore_process.stdin.close()
        except (BrokenPipeError, OSError):
            transfer_error.append(True)
            for process in (restic_process, restore_process):
                if process.poll() is None:
                    process.terminate()

    thread = threading.Thread(target=transfer, name="pyp-restore-stream", daemon=True)
    thread.start()
    try:
        while thread.is_alive():
            if restore_process.poll() not in (None, 0) and restic_process.poll() is None:
                restic_process.terminate()
            thread.join(timeout=0.1)
        restic_status = restic_process.wait(timeout=30)
        restore_status = restore_process.wait(timeout=30)
    except BaseException:
        for process in (restic_process, restore_process):
            if process.poll() is None:
                process.terminate()
        for process in (restic_process, restore_process):
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        thread.join(timeout=10)
        raise
    if restic_process.stdout is not None:
        restic_process.stdout.close()
    if transfer_error or restic_status != 0 or restore_status != 0:
        raise RestoreError("restore_archive_failed")


def _read_restored_metadata(container_id: str) -> tuple[str, str]:
    version_output = _docker_text(
        [
            "exec",
            "--user",
            "postgres",
            container_id,
            "psql",
            "-X",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "postgres",
            "-c",
            "SHOW server_version_num",
        ]
    )
    try:
        version_number = int(version_output)
    except ValueError:
        raise RestoreError("restore_postgres_version_unverified") from None
    if version_number // 10000 != POSTGRES_VERSION[0]:
        raise RestoreError("restore_postgres_version_mismatch")
    version = f"{version_number // 10000}.{version_number % 10000}"
    schema_head = _docker_text(
        [
            "exec",
            "--user",
            "postgres",
            container_id,
            "psql",
            "-X",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "postgres",
            "-c",
            "SELECT version_num FROM alembic_version ORDER BY version_num",
        ]
    )
    heads = [item for item in schema_head.splitlines() if item]
    if len(heads) != 1 or not SAFE_SCHEMA_HEAD.fullmatch(heads[0]):
        raise RestoreError("restore_schema_head_unverified")
    return version, heads[0]


def _cleanup_owned_container(run_id: str, attempt: str) -> None:
    identities = _owned_container_ids(run_id, attempt)
    if identities:
        _verify_container_identity_for_cleanup(identities[0], run_id, attempt)
        _docker(["container", "rm", "--force", "--volumes", identities[0]])
    if _owned_container_ids(run_id, attempt):
        raise RestoreError("restore_cleanup_unverified")


def _append_summary(environ: dict[str, str], receipt: dict[str, str]) -> None:
    path_value = environ.get("GITHUB_STEP_SUMMARY")
    if not path_value:
        raise RestoreError("restore_receipt_unavailable")
    allowed = {
        "run_id",
        "attempt",
        "sha",
        "status",
        "error_code",
        "snapshot_id",
        "postgres_version",
        "schema_head",
        "cleanup",
    }
    if set(receipt) != allowed:
        raise RestoreError("restore_receipt_invalid")
    for key, value in receipt.items():
        if key in {"run_id", "attempt"} and not value.isdigit():
            raise RestoreError("restore_receipt_invalid")
        if key == "sha" and not re.fullmatch(r"[0-9a-f]{40}", value):
            raise RestoreError("restore_receipt_invalid")
        if key == "snapshot_id" and value and not re.fullmatch(r"[0-9a-f]{8,64}", value):
            raise RestoreError("restore_receipt_invalid")
        if key == "schema_head" and value and not SAFE_SCHEMA_HEAD.fullmatch(value):
            raise RestoreError("restore_receipt_invalid")
        if key == "postgres_version" and value and not re.fullmatch(r"17\.[0-9]+(?:\.[0-9]+)?", value):
            raise RestoreError("restore_receipt_invalid")
        if key == "error_code" and value and not SAFE_CODE.fullmatch(value):
            raise RestoreError("restore_receipt_invalid")
        if key == "status" and value not in {"validated", "failed", "unknown"}:
            raise RestoreError("restore_receipt_invalid")
        if key == "cleanup" and value not in {"verified", "unverified"}:
            raise RestoreError("restore_receipt_invalid")
    lines = [
        "### Restauração PostgreSQL isolada",
        f"- Execução: `{receipt['run_id']}/{receipt['attempt']}`",
        f"- SHA: `{receipt['sha']}`",
        f"- Estado: `{receipt['status']}`",
        f"- Snapshot: `{receipt['snapshot_id'] or 'indisponível'}`",
        f"- PostgreSQL / Alembic: `{receipt['postgres_version'] or 'indisponível'}` / `{receipt['schema_head'] or 'indisponível'}`",
        f"- Cleanup: `{receipt['cleanup']}`",
    ]
    if receipt["error_code"]:
        lines.append(f"- Código sanitizado: `{receipt['error_code']}`")
    try:
        with Path(path_value).open("a", encoding="utf-8", newline="") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        raise RestoreError("restore_receipt_write_failed") from None


def _load_config(
    environ: dict[str, str], restic: Path, rclone: Path
) -> backup.GlobalPostgreSQLBackupConfig:
    repository = environ.get("GLOBAL_POSTGRESQL_BACKUP_REPOSITORY", "")
    password_file = environ.get("GLOBAL_POSTGRESQL_BACKUP_RESTIC_PASSWORD_FILE", "")
    rclone_file = environ.get("GLOBAL_POSTGRESQL_BACKUP_RCLONE_CONFIG_FILE", "")
    code_root = environ.get("GLOBAL_POSTGRESQL_BACKUP_CODE_ROOT", "")
    if not repository or not password_file or not rclone_file or not code_root:
        raise RestoreError("restore_configuration_unavailable")
    return backup.GlobalPostgreSQLBackupConfig(
        repository=repository,
        restic_password_file=Path(password_file),
        rclone_config_file=Path(rclone_file),
        repository_root=Path(code_root),
        restic_executable=str(restic),
        rclone_executable=str(rclone),
    )


def execute_isolated_restore(environ: dict[str, str] | None = None) -> int:
    environment = dict(os.environ if environ is None else environ)
    run_id, attempt = _execution_identity(
        environment.get("GITHUB_RUN_ID"), environment.get("GITHUB_RUN_ATTEMPT")
    )
    receipt = {
        "run_id": run_id,
        "attempt": attempt,
        "sha": environment.get("GITHUB_SHA", ""),
        "status": "failed",
        "error_code": "",
        "snapshot_id": "",
        "postgres_version": "",
        "schema_head": "",
        "cleanup": "unverified",
    }
    workspace: Path | None = None
    target_created = False
    result_code = 1
    old_signal_handlers: dict[int, Any] = {}

    def cancel(signum: int, _frame: object) -> None:
        raise RestoreError("restore_interrupted")

    for signum in (signal.SIGINT, signal.SIGTERM):
        old_signal_handlers[signum] = signal.signal(signum, cancel)
    try:
        workspace = _temp_workspace(environment, run_id, attempt)
        config = _load_config(environment, Path("restic"), Path("rclone"))
        backup._validate_config(config)
        restic, rclone = _install_restore_tools(workspace)
        config = backup.GlobalPostgreSQLBackupConfig(
            repository=config.repository,
            restic_password_file=config.restic_password_file,
            rclone_config_file=config.rclone_config_file,
            repository_root=config.repository_root,
            pg_dump_executable=config.pg_dump_executable,
            pg_restore_executable=config.pg_restore_executable,
            restic_executable=str(restic),
            rclone_executable=str(rclone),
        )
        image_id = _ensure_postgres_image()
        container_id = _create_isolated_postgres(run_id, attempt, image_id)
        target_created = True
        container_prefix = (
            *_docker_command([]),
            "exec",
            "--interactive",
            "--user",
            "postgres",
            container_id,
        )
        receipt["postgres_version"] = _wait_for_postgres(container_id)
        validated = backup.resolve_latest_validated_global_postgresql_snapshot(
            config,
            pg_restore_command_prefix=container_prefix,
        )
        receipt["snapshot_id"] = validated.snapshot_id
        restic_environment = backup._command_environment(
            config.restic_password_file,
            config.rclone_config_file,
            pgpass_file=None,
        )[1]
        _stream_archive_to_postgres(
            config=config,
            restic_environment=restic_environment,
            snapshot_id=validated.snapshot_id,
            container_id=container_id,
        )
        receipt["postgres_version"], receipt["schema_head"] = _read_restored_metadata(container_id)
        receipt["status"] = "validated"
        result_code = 0
    except RestoreError as error:
        receipt["error_code"] = error.code
        if error.code == "restore_interrupted":
            receipt["status"] = "unknown"
    except Exception:  # noqa: BLE001 - sanitize unexpected failures before writing the receipt
        receipt["error_code"] = "restore_internal_error"
    finally:
        cleanup_ok = True
        try:
            _cleanup_owned_container(run_id, attempt)
        except RestoreError:
            cleanup_ok = False
        try:
            _cleanup_temp_workspace(environment, run_id, attempt)
        except RestoreError:
            cleanup_ok = False
        receipt["cleanup"] = "verified" if cleanup_ok else "unverified"
        if not cleanup_ok:
            receipt["status"] = "unknown"
            receipt["error_code"] = "restore_cleanup_unverified"
            result_code = 1
        elif target_created and receipt["status"] == "failed" and not receipt["error_code"]:
            receipt["error_code"] = "restore_failed"
        try:
            _append_summary(environment, receipt)
        except RestoreError:
            result_code = 1
        for signum, handler in old_signal_handlers.items():
            signal.signal(signum, handler)
    return result_code


def cleanup_isolated_restore(environ: dict[str, str] | None = None) -> int:
    environment = dict(os.environ if environ is None else environ)
    run_id, attempt = _execution_identity(
        environment.get("GITHUB_RUN_ID"), environment.get("GITHUB_RUN_ATTEMPT")
    )
    container_ok = True
    workspace_ok = True
    try:
        _cleanup_owned_container(run_id, attempt)
    except RestoreError:
        container_ok = False
    try:
        _cleanup_temp_workspace(environment, run_id, attempt)
    except RestoreError:
        workspace_ok = False
    complete = container_ok and workspace_ok
    try:
        _append_cleanup_summary(environment, "verified" if complete else "unverified")
    except RestoreError:
        complete = False
    return 0 if complete else 1


def _append_cleanup_summary(environ: dict[str, str], status: str) -> None:
    path_value = environ.get("GITHUB_STEP_SUMMARY")
    if not path_value:
        raise RestoreError("restore_receipt_unavailable")
    line = f"- Cleanup final da restauração isolada: `{status}`"
    try:
        path = Path(path_value)
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if line not in current:
            with path.open("a", encoding="utf-8", newline="") as handle:
                handle.write(line + "\n")
    except OSError:
        raise RestoreError("restore_receipt_write_failed") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("operation", choices=("execute", "cleanup"))
    args = parser.parse_args(argv)
    if args.operation == "execute":
        return execute_isolated_restore()
    return cleanup_isolated_restore()


if __name__ == "__main__":
    raise SystemExit(main())
