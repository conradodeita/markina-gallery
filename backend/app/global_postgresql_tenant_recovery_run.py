"""Recover a tenant using a validated archive and a disposable copy of current data.

The caller owns a dedicated loopback PostgreSQL 17 cluster, marked at creation
for this authorized execution. Neither source nor target is supplied by name.
"""

from __future__ import annotations

import hashlib
import ipaddress
import os
import stat
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from app import global_postgresql_backup as backup
from app.global_postgresql_tenant_recovery import (
    TenantRecoveryError,
    TenantRecoveryResult,
    _execution_token,
    _expected_database_name,
    _expected_marker,
    recover_tenant_on_isolated_target,
)


def _isolator_socket(url) -> str | None:
    path = url.query.get("host")
    if path is None:
        return None
    if (
        os.name != "posix"
        or url.host is not None
        or url.password is not None
        or not isinstance(path, str)
        or not path.startswith("/")
        or not set(url.query) <= {"host", "application_name"}
    ):
        raise TenantRecoveryError("isolated_admin_socket_invalid")
    directory = Path(path)
    try:
        metadata = directory.stat()
        socket = (directory / f".s.PGSQL.{url.port or 5432}").lstat()
        if (
            directory.resolve(strict=True) != directory
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_mode & 0o077
            or not stat.S_ISSOCK(socket.st_mode)
            or socket.st_uid != metadata.st_uid
        ):
            raise TenantRecoveryError("isolated_admin_socket_invalid")
    except (OSError, RuntimeError):
        raise TenantRecoveryError("isolated_admin_socket_invalid") from None
    return path


def _check_isolator(connection: Connection, marker: str) -> None:
    database, address, version, comment = connection.exec_driver_sql(
        "SELECT current_database(), host(inet_server_addr()), "
        "current_setting('server_version_num')::int, "
        "shobj_description(oid, 'pg_database') FROM pg_database "
        "WHERE datname = current_database()"
    ).one()
    if (
        database != "postgres"
        or comment != marker
        or (address is None and _isolator_socket(connection.engine.url) is None)
        or (address is not None and not ipaddress.ip_address(address).is_loopback)
        or version // 10000 != backup.PINNED_POSTGRESQL_MAJOR
    ):
        raise TenantRecoveryError("isolator_identity_mismatch")


@contextmanager
def _new_database(admin: Connection, kind: str, token: str, attempt: int) -> Iterator[Engine]:
    name = _expected_database_name(kind, token, attempt)
    marker = _expected_marker(kind, token, attempt)
    if len(name) > 63:
        raise TenantRecoveryError("database_name_too_long")
    # Identifiers and literal contain only fixed words, validated UUID hex and an integer.
    admin.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
    oid = admin.scalar(text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": name})
    try:
        admin.exec_driver_sql(f"""COMMENT ON DATABASE "{name}" IS '{marker}'""")
        url = admin.engine.url.set(database=name).update_query_dict({"application_name": marker})
        engine = create_engine(url, hide_parameters=True)
        try:
            yield engine
        finally:
            engine.dispose()
    finally:
        _check_isolator(admin, f"pyp-tenant-isolator:{token}:{attempt}")
        current = admin.scalar(
            text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": name}
        )
        if oid is None or current != oid:
            raise TenantRecoveryError("cleanup_identity_mismatch")
        admin.exec_driver_sql(f'DROP DATABASE "{name}"')
        if (
            admin.scalar(text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": name})
            is not None
        ):
            raise TenantRecoveryError("cleanup_absence_unverified")


def _restore_stream(producer_args, producer_env, target, config, snapshot=None) -> None:
    socket_dir = _isolator_socket(target.url)
    libpq_url = target.url.difference_update_query(["host"]) if socket_dir else target.url
    database, public_url = backup._database_url_without_password(
        libpq_url.render_as_string(hide_password=False)
    )
    with backup._temporary_pgpass(database) as password, ExitStack() as children:
        pg_env = backup._base_environment()
        if password:
            pg_env["PGPASSFILE"] = str(password)

        def child(args, env, **pipes):
            process = subprocess.Popen(args, env=env, stderr=subprocess.DEVNULL, **pipes)
            children.enter_context(process)
            children.callback(lambda: process.kill() if process.poll() is None else None)
            return process

        try:
            reader = child(
                producer_args, producer_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE
            )
            writer = child(
                [
                    config.pg_restore_executable,
                    "--exit-on-error",
                    "--no-owner",
                    "--no-privileges",
                    "--no-password",
                    "--dbname",
                    (
                        libpq_url.set(drivername="postgresql")
                        .update_query_dict({"host": socket_dir})
                        .render_as_string()
                        if socket_dir
                        else public_url.render_as_string()
                    ),
                ],
                pg_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
            )
            digest = hashlib.sha256()
            size = 0
            with reader.stdout, writer.stdin:
                while chunk := reader.stdout.read(1024 * 1024):
                    if snapshot:
                        digest.update(chunk)
                        size += len(chunk)
                    writer.stdin.write(chunk)
            if reader.wait() or writer.wait():
                raise TenantRecoveryError("archive_restore_failed")
            if snapshot and (
                size != snapshot.archive_size_bytes or digest.hexdigest() != snapshot.archive_sha256
            ):
                raise TenantRecoveryError("restored_snapshot_digest_mismatch")
        except OSError:
            raise TenantRecoveryError("archive_restore_failed") from None


@contextmanager
def recover_latest_tenant(
    config: backup.GlobalPostgreSQLBackupConfig,
    *,
    current_database_url: str,
    expected_snapshot_id: str,
    isolated_admin: Engine,
    tenant_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    attempt: int,
) -> Iterator[tuple[backup.GlobalPostgreSQLValidatedSnapshot, TenantRecoveryResult, Engine]]:
    """Yield the verified target for inspection during the authorized run only."""
    token, attempt = _execution_token(execution_id, attempt)
    tenant_id = uuid.UUID(str(tenant_id))
    url = isolated_admin.url
    if (
        url.get_backend_name() != "postgresql"
        or url.database != "postgres"
        or ((url.host not in {"127.0.0.1", "::1"} or url.query) and _isolator_socket(url) is None)
    ):
        raise TenantRecoveryError("isolated_admin_url_invalid")
    current, public_current = backup._database_url_without_password(current_database_url)
    if not current.host or not current.port or not current.database:
        raise TenantRecoveryError("current_database_endpoint_missing")
    with isolated_admin.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
        _check_isolator(admin, f"pyp-tenant-isolator:{token}:{attempt}")
        snapshot = backup.resolve_latest_validated_global_postgresql_snapshot(config)
        if snapshot.snapshot_id != expected_snapshot_id:
            raise TenantRecoveryError("approved_snapshot_mismatch")
        password, rclone = backup._validate_config(config)
        with ExitStack() as run:
            source = run.enter_context(_new_database(admin, "source", token, attempt))
            target = run.enter_context(_new_database(admin, "target", token, attempt))
            with backup._temporary_pgpass(current) as pgpass:
                pg_env, restic_env = backup._command_environment(
                    password, rclone, pgpass_file=pgpass
                )
                _restore_stream(
                    [
                        config.restic_executable,
                        "-r",
                        config.repository,
                        "dump",
                        snapshot.snapshot_id,
                        backup.ARCHIVE_FILENAME,
                    ],
                    restic_env,
                    source,
                    config,
                    snapshot,
                )
                _restore_stream(
                    [
                        config.pg_dump_executable,
                        "--format=custom",
                        "--no-password",
                        "--dbname",
                        public_current.render_as_string(),
                    ],
                    pg_env,
                    target,
                    config,
                )
            result = recover_tenant_on_isolated_target(
                source, target, tenant_id=tenant_id, execution_id=execution_id, attempt=attempt
            )
            yield snapshot, result, target


def resolve_selective_binding(
    ledger: Engine,
    *,
    operation_id: uuid.UUID,
    workflow_run_id: int,
    workflow_attempt: int,
    workflow_sha: str,
) -> tuple[uuid.UUID, str]:
    """Resolve an approved tenant and snapshot for an exact linked run."""
    from app.auth import GlobalPostgreSQLBackupOperation
    from app.system_monitor.access import is_owner

    operation = GlobalPostgreSQLBackupOperation.__table__
    with ledger.connect() as connection:
        binding = (
            connection.execute(
                operation.select().where(
                    operation.c.id == operation_id,
                    operation.c.action == "prepare_restore",
                    operation.c.status == "running",
                    operation.c.workflow_run_id == workflow_run_id,
                    operation.c.workflow_run_attempt == workflow_attempt,
                    operation.c.selective_workflow_sha == workflow_sha,
                    operation.c.selective_tenant_id.is_not(None),
                    operation.c.restore_receipt_sha256.is_(None),
                )
            )
            .mappings()
            .one_or_none()
        )
        if binding is None or not binding["selective_snapshot_id"]:
            raise TenantRecoveryError("selective_operation_binding_invalid")
        if not is_owner(connection, binding["actor_admin_id"]):
            raise TenantRecoveryError("selective_operation_owner_unavailable")
        return binding["selective_tenant_id"], binding["selective_snapshot_id"]


@contextmanager
def recover_bound_tenant(
    config: backup.GlobalPostgreSQLBackupConfig,
    *,
    ledger: Engine,
    isolated_admin: Engine,
    operation_id: uuid.UUID,
    workflow_run_id: int,
    workflow_attempt: int,
    workflow_sha: str,
) -> Iterator[tuple[backup.GlobalPostgreSQLValidatedSnapshot, TenantRecoveryResult, Engine]]:
    """Resolve the tenant only from the ledger linked to this protected run."""
    tenant_id, snapshot_id = resolve_selective_binding(
        ledger,
        operation_id=operation_id,
        workflow_run_id=workflow_run_id,
        workflow_attempt=workflow_attempt,
        workflow_sha=workflow_sha,
    )
    with recover_latest_tenant(
        config,
        current_database_url=ledger.url.render_as_string(hide_password=False),
        expected_snapshot_id=snapshot_id,
        isolated_admin=isolated_admin,
        tenant_id=tenant_id,
        execution_id=operation_id,
        attempt=workflow_attempt,
    ) as restored:
        yield restored


def execute_bound_tenant_recovery(
    config: backup.GlobalPostgreSQLBackupConfig,
    *,
    ledger: Engine,
    isolated_admin: Engine,
    operation_id: uuid.UUID,
    workflow_run_id: int,
    workflow_attempt: int,
    workflow_sha: str,
) -> dict[str, str | int]:
    """Emit the database receipt only after cleanup succeeds."""
    with recover_bound_tenant(
        config,
        ledger=ledger,
        isolated_admin=isolated_admin,
        operation_id=operation_id,
        workflow_run_id=workflow_run_id,
        workflow_attempt=workflow_attempt,
        workflow_sha=workflow_sha,
    ) as (snapshot, _result, _target):
        receipt = {
            "operation_id": str(operation_id),
            "workflow_run_id": workflow_run_id,
            "workflow_attempt": workflow_attempt,
            "workflow_sha": workflow_sha,
            "snapshot_id": snapshot.snapshot_id,
            "archive_sha256": snapshot.archive_sha256,
            "database_cleanup": "verified",
        }
    return receipt
