"""Provision and verify the PostgreSQL isolator owned by one protected run."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from restore_global_postgresql_backup import (
    HEX64,
    POSTGRES_IMAGE,
    TEMPFS_SPEC,
    RestoreError,
    _docker,
    _docker_text,
    _ensure_postgres_image,
    _execution_identity,
)

_LABEL = "io.pickyourpic.selective-postgresql-recovery"
_SOCKET = "/pyp-socket"
# The official entrypoint uses its default socket when initializing the cluster.
_START = (
    "chown postgres:postgres /pyp-socket && chmod 700 /pyp-socket "
    "&& exec docker-entrypoint.sh postgres -c listen_addresses= "
    "-c unix_socket_directories=/var/run/postgresql,/pyp-socket"
)


def _inspect(kind: str, name: str) -> dict:
    try:
        record = json.loads(
            _docker_text([kind, "inspect", "--format", "{{json .}}", name])
        )
    except (ValueError, TypeError):
        raise RestoreError("selective_resource_inspection_invalid") from None
    if not isinstance(record, dict):
        raise RestoreError("selective_resource_inspection_invalid")
    return record


def _names(kind: str, name: str) -> set[str]:
    if kind == "container":
        return set(
            _docker_text(
                [
                    "container",
                    "ls",
                    "-a",
                    "--format",
                    "{{.Names}}",
                    "--filter",
                    f"name=^/{name}$",
                ]
            ).splitlines()
        )
    return set(
        _docker_text(
            ["volume", "ls", "--format", "{{.Name}}", "--filter", f"name=^{name}$"]
        ).splitlines()
    )


def _volume_path(name: str, labels: dict[str, str]) -> Path:
    volume = _inspect("volume", name)
    path = Path(volume.get("Mountpoint") or "")
    if (
        volume.get("Name") != name
        or volume.get("Driver") != "local"
        or volume.get("Options") not in (None, {})
        or volume.get("Labels") != labels
        or not path.is_absolute()
        or path.parts[-3:] != ("volumes", name, "_data")
        or path.resolve() != path
    ):
        raise RestoreError("selective_socket_volume_unverified")
    return path


def _verify_container(
    container_id: str, name: str, labels: dict[str, str], image_id: str
) -> None:
    container = _inspect("container", container_id)
    config = container.get("Config") or {}
    host = container.get("HostConfig") or {}
    mounts = container.get("Mounts")
    if (
        container.get("Id") != container_id
        or container.get("Name") != f"/{name}"
        or container.get("Image") != image_id
        or config.get("Labels") != labels
        or host.get("NetworkMode") != "none"
        or host.get("PortBindings") not in (None, {})
        or host.get("Privileged") is not False
        or host.get("Tmpfs")
        != {"/var/lib/postgresql/data": TEMPFS_SPEC.split(":", 1)[1]}
        or not isinstance(mounts, list)
        or len(mounts) != 1
        or mounts[0].get("Type") != "volume"
        or mounts[0].get("Name") != name
        or mounts[0].get("Destination") != _SOCKET
    ):
        raise RestoreError("selective_isolator_unverified")


def _mark_ready_target(container_id: str, operation_id: UUID, attempt: str) -> None:
    for _ in range(30):
        try:
            executable = _docker_text(
                ["exec", container_id, "cat", "/proc/1/comm"], timeout=5
            )
            if executable != "postgres":
                time.sleep(1)
                continue
            _docker(
                ["exec", container_id, "pg_isready", "-h", _SOCKET, "-U", "postgres"],
                timeout=5,
            )
            break
        except RestoreError:
            time.sleep(1)
    else:
        raise RestoreError("selective_isolator_postgres_unavailable")
    marker = f"pyp-tenant-isolator:{operation_id.hex}:{attempt}"
    _docker(
        [
            "exec",
            container_id,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            _SOCKET,
            "-U",
            "postgres",
            "-d",
            "postgres",
            "-c",
            f"COMMENT ON DATABASE postgres IS '{marker}'",
        ]
    )


@contextmanager
def provision_selective_postgres(
    run_id: str, attempt: str, *, operation_id: UUID
) -> Iterator[tuple[str, Path]]:
    """Yield the verified container ID and private socket directory."""
    run_id, attempt = _execution_identity(run_id, attempt)
    if not isinstance(operation_id, UUID) or not operation_id.int:
        raise RestoreError("selective_operation_id_invalid")
    name = f"pyp-tenant-pg-{run_id}-{attempt}"
    labels = {f"{_LABEL}.run": run_id, f"{_LABEL}.attempt": attempt}
    label_args = [
        item for key, value in labels.items() for item in ("--label", f"{key}={value}")
    ]
    if _names("container", name) or _names("volume", name):
        raise RestoreError("selective_resource_identity_conflict")
    image_id = _ensure_postgres_image()
    container_id = None
    try:
        if _docker_text(["volume", "create", *label_args, "--name", name]) != name:
            raise RestoreError("selective_socket_volume_unverified")
        socket_path = _volume_path(name, labels)
        container_id = _docker_text(
            [
                "run",
                "--detach",
                "--pull=never",
                "--name",
                name,
                *label_args,
                "--network",
                "none",
                "--tmpfs",
                TEMPFS_SPEC,
                "--memory=768m",
                "--cpus=1",
                "--mount",
                f"type=volume,source={name},target={_SOCKET}",
                "--env",
                "POSTGRES_HOST_AUTH_METHOD=trust",
                "--entrypoint",
                "bash",
                POSTGRES_IMAGE,
                "-ec",
                _START,
            ]
        )
        if not HEX64.fullmatch(container_id):
            raise RestoreError("selective_isolator_unverified")
        _verify_container(container_id, name, labels, image_id)
        _mark_ready_target(container_id, operation_id, attempt)
        yield container_id, socket_path
    finally:
        _cleanup_resources(name, labels, image_id, container_id)


def _cleanup_resources(
    name: str, labels: dict[str, str], image_id: str, container_id: str | None
) -> None:
    if name in _names("container", name):
        if not container_id or not HEX64.fullmatch(container_id):
            # A daemon error may have left a container. Recover identity by inspecting
            # the unique name, then enforce all ownership checks before removal.
            container_id = _inspect("container", name).get("Id")
        if not isinstance(container_id, str) or not HEX64.fullmatch(container_id):
            raise RestoreError("selective_isolator_cleanup_unverified")
        _verify_container(container_id, name, labels, image_id)
        _docker(["container", "rm", "--force", container_id])
        if _names("container", name):
            raise RestoreError("selective_isolator_cleanup_unverified")
    if name in _names("volume", name):
        _volume_path(name, labels)
        _docker(["volume", "rm", name])
        if _names("volume", name):
            raise RestoreError("selective_socket_cleanup_unverified")


def cleanup_selective_postgres(run_id: str, attempt: str) -> None:
    """Repeat exact identity-checked cleanup after a disconnected launcher."""
    run_id, attempt = _execution_identity(run_id, attempt)
    name = f"pyp-tenant-pg-{run_id}-{attempt}"
    labels = {f"{_LABEL}.run": run_id, f"{_LABEL}.attempt": attempt}
    if not _names("container", name) and not _names("volume", name):
        return
    # Cleanup never pulls or provisions an image.
    image_id = _docker_text(["image", "inspect", "--format", "{{.Id}}", POSTGRES_IMAGE])
    if not image_id.startswith("sha256:") or not HEX64.fullmatch(image_id[7:]):
        raise RestoreError("selective_cleanup_image_unverified")
    _cleanup_resources(name, labels, image_id, None)


def execute_selective_postgres(
    config,
    *,
    ledger,
    operation_id: UUID,
    run_id: str,
    attempt: str,
    sha: str,
) -> dict[str, str | int]:
    """Run the bound recovery and return success after Docker cleanup."""
    from app.global_postgresql_tenant_recovery_run import (
        execute_bound_tenant_recovery,
        resolve_selective_binding,
    )
    from sqlalchemy import URL, create_engine

    run_id, attempt = _execution_identity(run_id, attempt)
    resolve_selective_binding(
        ledger,
        operation_id=operation_id,
        workflow_run_id=int(run_id),
        workflow_attempt=int(attempt),
        workflow_sha=sha,
    )
    with provision_selective_postgres(run_id, attempt, operation_id=operation_id) as (
        _container_id,
        socket_path,
    ):
        admin = create_engine(
            URL.create(
                "postgresql+psycopg",
                username="postgres",
                database="postgres",
                query={"host": str(socket_path)},
            ),
            hide_parameters=True,
        )
        try:
            receipt = execute_bound_tenant_recovery(
                config,
                ledger=ledger,
                isolated_admin=admin,
                operation_id=operation_id,
                workflow_run_id=int(run_id),
                workflow_attempt=int(attempt),
                workflow_sha=sha,
            )
        finally:
            admin.dispose()
    return {**receipt, "isolator_cleanup": "verified"}
