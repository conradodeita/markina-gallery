"""Agendamento diário e estado sanitizado do backup PostgreSQL global."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import (
    GlobalPostgreSQLBackupOperation,
    GlobalPostgreSQLBackupRun,
    SessionLocal,
    database_url,
    engine,
    now,
)
from app.global_postgresql_backup import (
    GlobalPostgreSQLBackupConfig,
    GlobalPostgreSQLBackupError,
    GlobalPostgreSQLBackupReceipt,
    GlobalPostgreSQLBackupRetentionReceipt,
    apply_global_postgresql_backup_retention,
    create_global_postgresql_backup,
    global_postgresql_backup_snapshot_is_present,
    verify_global_postgresql_backup_snapshot,
)

_LOGGER = logging.getLogger("app.global_postgresql_backup")
_ADVISORY_LOCK_KEY = 5_795_187_095_217_168_897
_SAFE_ERROR_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_PREFLIGHT_FAILURES = frozenset(
    {
        "configuration_invalid",
        "tool_unavailable",
        "tool_version_unverified",
        "tool_version_mismatch",
        "database_configuration_invalid",
        "database_credentials_permissions_unverified",
    }
)
_OPERATION_ERROR_CODES = frozenset({
    "backup_disabled",
    "daily_backup_already_completed",
    "daily_backup_already_uncertain",
    "daily_backup_unavailable",
    "isolated_target_unavailable",
    "snapshot_unavailable",
    "configuration_invalid",
    "tool_unavailable",
    "tool_version_unverified",
    "tool_version_mismatch",
    "database_configuration_invalid",
    "database_credentials_permissions_unverified",
    "database_configuration_cleanup_failed",
    "backup_execution_failed",
    "pg_dump_failed",
    "snapshot_create_failed",
    "snapshot_readback_failed",
    "backup_receipt_invalid",
    "retention_receipt_invalid",
    "retention_forget_unverified",
    "retention_inventory_failed",
    "retention_inventory_invalid",
    "retention_result_unverified",
    "retention_scope_ambiguous",
    "retention_target_invalid",
    "retention_target_not_latest",
    "retention_target_unverified",
    "operation_failed",
    "operation_interrupted",
})


def _safe_error_code(value: object) -> str:
    return (
        value
        if isinstance(value, str) and _SAFE_ERROR_CODE.fullmatch(value)
        else "backup_operation_failed"
    )


def _safe_operation_error_code(value: object) -> str:
    return value if isinstance(value, str) and value in _OPERATION_ERROR_CODES else "operation_failed"


def _enabled_from_environment() -> bool:
    return os.getenv("GLOBAL_POSTGRESQL_BACKUP_ENABLED", "false").strip().lower() == "true"


def _config_from_environment() -> GlobalPostgreSQLBackupConfig:
    names = (
        "GLOBAL_POSTGRESQL_BACKUP_REPOSITORY",
        "GLOBAL_POSTGRESQL_BACKUP_RESTIC_PASSWORD_FILE",
        "GLOBAL_POSTGRESQL_BACKUP_RCLONE_CONFIG_FILE",
        "GLOBAL_POSTGRESQL_BACKUP_CODE_ROOT",
    )
    values = {name: os.getenv(name) for name in names}
    if any(not value for value in values.values()):
        raise GlobalPostgreSQLBackupError("configuration_invalid")
    return GlobalPostgreSQLBackupConfig(
        repository=values[names[0]],
        restic_password_file=Path(values[names[1]]),
        rclone_config_file=Path(values[names[2]]),
        repository_root=Path(values[names[3]]),
    )


@contextmanager
def _postgres_advisory_lock(database_engine: Engine) -> Iterator[bool]:
    """Mantém um lock de sessão enquanto o backup chama processos externos."""
    if database_engine.dialect.name != "postgresql":
        yield False
        return

    connection = database_engine.connect()
    acquired = False
    try:
        acquired = bool(
            connection.execute(
                text("SELECT pg_try_advisory_lock(:lock_key)"),
                {"lock_key": _ADVISORY_LOCK_KEY},
            ).scalar_one()
        )
        connection.commit()
        yield acquired
    finally:
        if acquired:
            try:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"),
                    {"lock_key": _ADVISORY_LOCK_KEY},
                ).scalar_one()
                connection.commit()
            except SQLAlchemyError:
                _LOGGER.warning("Global backup advisory lock release was not confirmed.")
        connection.close()


def _recover_interrupted_runs(session_factory, *, current_day: date, instant: datetime) -> bool:
    """Marca execuções deixadas abertas; devolve True se hoje já foi tentado."""
    with session_factory() as db:
        running = list(
            db.scalars(
                select(GlobalPostgreSQLBackupRun).where(
                    GlobalPostgreSQLBackupRun.status == "running",
                )
            )
        )
        current_day_was_running = False
        for run in running:
            current_day_was_running |= run.scheduled_day == current_day
            run.status = "unknown"
            run.verified = False
            run.error_code = "worker_interrupted"
            run.finished_at = instant
            run.duration_ms = max(
                int((instant - _as_utc(run.started_at)).total_seconds() * 1000),
                0,
            )
        if running:
            db.commit()
        return current_day_was_running


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _claim_daily_run(session_factory, *, scheduled_day: date, instant: datetime) -> UUID | None:
    if _recover_interrupted_runs(session_factory, current_day=scheduled_day, instant=instant):
        return None

    run = GlobalPostgreSQLBackupRun(
        scheduled_day=scheduled_day,
        status="running",
        started_at=instant,
        verified=False,
    )
    with session_factory() as db:
        existing = db.scalar(
            select(GlobalPostgreSQLBackupRun.id).where(
                GlobalPostgreSQLBackupRun.scheduled_day == scheduled_day,
            )
        )
        if existing is not None:
            return None
        db.add(run)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return None
        return run.id


def _finish_run(
    session_factory,
    *,
    run_id: UUID,
    instant: datetime,
    started_at: datetime,
    status: str,
    error_code: str | None = None,
    receipt: GlobalPostgreSQLBackupReceipt | None = None,
    retention_status: str = "unknown",
) -> None:
    values: dict[str, Any] = {
        "status": status,
        "finished_at": instant,
        "duration_ms": max(int((instant - started_at).total_seconds() * 1000), 0),
        "verified": bool(receipt and receipt.verified and status == "validated"),
        "retention_status": retention_status,
        "error_code": _safe_error_code(error_code) if error_code else None,
        "snapshot_id": receipt.snapshot_id if receipt and status == "validated" else None,
        "dump_size_bytes": receipt.dump_size_bytes if receipt and status == "validated" else None,
    }
    with session_factory() as db:
        result = db.execute(
            update(GlobalPostgreSQLBackupRun)
            .where(
                GlobalPostgreSQLBackupRun.id == run_id,
                GlobalPostgreSQLBackupRun.status == "running",
            )
            .values(**values)
        )
        if result.rowcount == 1:
            db.commit()
        else:
            db.rollback()


def _finish_retention(
    session_factory,
    *,
    run_id: UUID,
    snapshot_id: str,
    retention_status: str,
    snapshot_present: bool = True,
) -> bool:
    backup_status = "validated" if snapshot_present else "unknown"
    values: dict[str, Any] = {
        "status": backup_status,
        "verified": snapshot_present,
        "retention_status": retention_status,
        "error_code": None if retention_status == "complete" else "retention_failed",
    }
    if not snapshot_present:
        values.update(snapshot_id=None, dump_size_bytes=None)
    with session_factory() as db:
        result = db.execute(
            update(GlobalPostgreSQLBackupRun)
            .where(
                GlobalPostgreSQLBackupRun.id == run_id,
                GlobalPostgreSQLBackupRun.status == "validated",
                GlobalPostgreSQLBackupRun.verified.is_(True),
                GlobalPostgreSQLBackupRun.snapshot_id == snapshot_id,
            )
            .values(**values)
        )
        if result.rowcount == 1:
            db.commit()
            return True
        db.rollback()
        return False


def _process_scheduled_global_postgresql_backup_locked(
    *,
    session_factory,
    observed_at: datetime,
    clock: Callable[[], datetime],
    config_loader: Callable[[], GlobalPostgreSQLBackupConfig],
    database_url_loader: Callable[[], str],
    backup_runner: Callable[[str, GlobalPostgreSQLBackupConfig], GlobalPostgreSQLBackupReceipt],
    retention_runner: Callable[
        [GlobalPostgreSQLBackupConfig, str], GlobalPostgreSQLBackupRetentionReceipt
    ],
    snapshot_presence_checker: Callable[[GlobalPostgreSQLBackupConfig, str], bool],
) -> bool:
    scheduled_day = observed_at.date()
    run_id = _claim_daily_run(session_factory, scheduled_day=scheduled_day, instant=observed_at)
    if run_id is None:
        return False

    try:
        config = config_loader()
        database = database_url_loader()
    except GlobalPostgreSQLBackupError as exc:
        _finish_run(
            session_factory,
            run_id=run_id,
            instant=_as_utc(clock()),
            started_at=observed_at,
            status="failed",
            error_code=exc.code,
        )
        return True
    except Exception:  # noqa: BLE001 - config-stage errors precede any remote side effect
        _finish_run(
            session_factory,
            run_id=run_id,
            instant=_as_utc(clock()),
            started_at=observed_at,
            status="failed",
            error_code="configuration_invalid",
        )
        return True

    try:
        receipt = backup_runner(database, config)
    except GlobalPostgreSQLBackupError as exc:
        safe_code = _safe_error_code(exc.code)
        status = "failed" if safe_code in _PREFLIGHT_FAILURES else "unknown"
        _finish_run(
            session_factory,
            run_id=run_id,
            instant=_as_utc(clock()),
            started_at=observed_at,
            status=status,
            error_code=safe_code,
        )
        return True
    except Exception:  # noqa: BLE001 - unexpected post-start errors have an uncertain remote result
        _finish_run(
            session_factory,
            run_id=run_id,
            instant=_as_utc(clock()),
            started_at=observed_at,
            status="unknown",
            error_code="backup_operation_failed",
        )
        return True

    if (
        not receipt.verified
        or not re.fullmatch(r"[0-9a-f]{8,64}", receipt.snapshot_id)
        or receipt.dump_size_bytes <= 0
    ):
        _finish_run(
            session_factory,
            run_id=run_id,
            instant=_as_utc(clock()),
            started_at=observed_at,
            status="unknown",
            error_code="backup_receipt_invalid",
        )
        return True

    _finish_run(
        session_factory,
        run_id=run_id,
        instant=_as_utc(clock()),
        started_at=observed_at,
        status="validated",
        receipt=receipt,
        retention_status="pending",
    )
    retention_status = "complete"
    snapshot_present = True
    try:
        retention_receipt = retention_runner(config, receipt.snapshot_id)
        if (
            retention_receipt.snapshot_id != receipt.snapshot_id
            or retention_receipt.removed_snapshot_count < 0
        ):
            raise GlobalPostgreSQLBackupError("retention_receipt_invalid")
    except Exception:  # noqa: BLE001 - retention errors never invalidate unverified details
        retention_status = "failed"
        try:
            snapshot_present = snapshot_presence_checker(config, receipt.snapshot_id) is True
        except Exception:  # noqa: BLE001 - cannot prove presence, so fail closed
            snapshot_present = False
    _finish_retention(
        session_factory,
        run_id=run_id,
        snapshot_id=receipt.snapshot_id,
        retention_status=retention_status,
        snapshot_present=snapshot_present,
    )
    return True


def process_scheduled_global_postgresql_backup(
    *,
    session_factory=SessionLocal,
    database_engine: Engine = engine,
    enabled: bool | None = None,
    instant: datetime | None = None,
    clock: Callable[[], datetime] = now,
    config_loader: Callable[[], GlobalPostgreSQLBackupConfig] = _config_from_environment,
    database_url_loader: Callable[[], str] = database_url,
    backup_runner: Callable[
        [str, GlobalPostgreSQLBackupConfig], GlobalPostgreSQLBackupReceipt
    ] = create_global_postgresql_backup,
    retention_runner: Callable[
        [GlobalPostgreSQLBackupConfig, str], GlobalPostgreSQLBackupRetentionReceipt
    ] = apply_global_postgresql_backup_retention,
    snapshot_presence_checker: Callable[
        [GlobalPostgreSQLBackupConfig, str], bool
    ] = global_postgresql_backup_snapshot_is_present,
    lock_provider=_postgres_advisory_lock,
) -> bool:
    """Executa no máximo um backup diário e registra somente metadados sanitizados."""
    if not (_enabled_from_environment() if enabled is None else enabled is True):
        return False

    observed_at = _as_utc(instant or clock())
    try:
        with lock_provider(database_engine) as lock_acquired:
            if not lock_acquired:
                return False
            return _process_scheduled_global_postgresql_backup_locked(
                session_factory=session_factory,
                observed_at=observed_at,
                clock=clock,
                config_loader=config_loader,
                database_url_loader=database_url_loader,
                backup_runner=backup_runner,
                retention_runner=retention_runner,
                snapshot_presence_checker=snapshot_presence_checker,
            )
    except SQLAlchemyError:
        _LOGGER.warning("Global PostgreSQL backup scheduler could not claim or persist state.")
        return False


def _mark_interrupted_backup_operations(session_factory, *, instant: datetime) -> int:
    with session_factory() as db:
        rows = list(db.scalars(
            select(GlobalPostgreSQLBackupOperation)
            .where(GlobalPostgreSQLBackupOperation.status == "running")
            .with_for_update(skip_locked=True)
        ))
        for operation in rows:
            operation.status = "unknown"
            operation.error_code = "operation_interrupted"
            operation.finished_at = instant
            operation.updated_at = instant
        if rows:
            db.commit()
        return len(rows)


def _backup_operation_work_exists(session_factory) -> bool:
    with session_factory() as db:
        return db.scalar(
            select(GlobalPostgreSQLBackupOperation.id)
            .where(GlobalPostgreSQLBackupOperation.status.in_(("requested", "running")))
            .limit(1)
        ) is not None


def _claim_next_backup_operation(session_factory, *, instant: datetime) -> UUID | None:
    with session_factory() as db:
        operation = db.scalar(
            select(GlobalPostgreSQLBackupOperation)
            .where(GlobalPostgreSQLBackupOperation.status == "requested")
            .order_by(
                GlobalPostgreSQLBackupOperation.created_at,
                GlobalPostgreSQLBackupOperation.id,
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if operation is None:
            return None
        operation_id = operation.id
        claimed = db.execute(
            update(GlobalPostgreSQLBackupOperation)
            .where(
                GlobalPostgreSQLBackupOperation.id == operation_id,
                GlobalPostgreSQLBackupOperation.status == "requested",
            )
            .values(status="running", started_at=instant, updated_at=instant)
        )
        if claimed.rowcount != 1:
            db.rollback()
            return None
        db.commit()
        return operation_id


def _finish_backup_operation(
    session_factory,
    *,
    operation_id: UUID,
    instant: datetime,
    status: str,
    error_code: str | None = None,
    backup_run_id: UUID | None = None,
) -> bool:
    if status not in {"validated", "failed", "unknown", "unavailable"}:
        raise ValueError("Invalid terminal backup operation status")
    if status == "validated":
        if backup_run_id is None or error_code is not None:
            raise ValueError("Validated backup operations require a run and no error")
    elif error_code is None:
        raise ValueError("Failed backup operations require a sanitized error code")
    values: dict[str, Any] = {
        "status": status,
        "updated_at": instant,
        "finished_at": instant,
        "error_code": _safe_operation_error_code(error_code) if error_code else None,
    }
    if backup_run_id is not None:
        values["backup_run_id"] = backup_run_id
    with session_factory() as db:
        result = db.execute(
            update(GlobalPostgreSQLBackupOperation)
            .where(
                GlobalPostgreSQLBackupOperation.id == operation_id,
                GlobalPostgreSQLBackupOperation.status == "running",
            )
            .values(**values)
        )
        if result.rowcount == 1:
            db.commit()
            return True
        db.rollback()
        return False


def process_next_global_postgresql_backup_operation(
    *,
    session_factory=SessionLocal,
    database_engine: Engine = engine,
    enabled: bool | None = None,
    instant: datetime | None = None,
    clock: Callable[[], datetime] = now,
    config_loader: Callable[[], GlobalPostgreSQLBackupConfig] = _config_from_environment,
    database_url_loader: Callable[[], str] = database_url,
    backup_runner: Callable[
        [str, GlobalPostgreSQLBackupConfig], GlobalPostgreSQLBackupReceipt
    ] = create_global_postgresql_backup,
    retention_runner: Callable[
        [GlobalPostgreSQLBackupConfig, str], GlobalPostgreSQLBackupRetentionReceipt
    ] = apply_global_postgresql_backup_retention,
    snapshot_presence_checker: Callable[
        [GlobalPostgreSQLBackupConfig, str], bool
    ] = global_postgresql_backup_snapshot_is_present,
    verification_runner: Callable[
        [GlobalPostgreSQLBackupConfig, str, int], GlobalPostgreSQLBackupReceipt
    ] = verify_global_postgresql_backup_snapshot,
    lock_provider=_postgres_advisory_lock,
) -> bool:
    """Claim and process one manual operation under the same lock as the daily job."""
    if not _backup_operation_work_exists(session_factory):
        return False
    observed_at = _as_utc(instant or clock())
    operation_id: UUID | None = None
    recovered_count = 0
    try:
        with lock_provider(database_engine) as lock_acquired:
            if not lock_acquired:
                return False
            recovered_count = _mark_interrupted_backup_operations(
                session_factory,
                instant=observed_at,
            )
            operation_id = _claim_next_backup_operation(
                session_factory,
                instant=observed_at,
            )
            if operation_id is None:
                return recovered_count > 0

            with session_factory() as db:
                operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
                if operation is None:
                    return recovered_count > 0
                action = operation.action

            if action == "prepare_restore":
                _finish_backup_operation(
                    session_factory,
                    operation_id=operation_id,
                    instant=_as_utc(clock()),
                    status="unavailable",
                    error_code="isolated_target_unavailable",
                )
                return True

            if action == "create_backup":
                active = _enabled_from_environment() if enabled is None else enabled is True
                if not active:
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="unavailable",
                        error_code="backup_disabled",
                    )
                    return True
                scheduled_ran = _process_scheduled_global_postgresql_backup_locked(
                    session_factory=session_factory,
                    observed_at=observed_at,
                    clock=clock,
                    config_loader=config_loader,
                    database_url_loader=database_url_loader,
                    backup_runner=backup_runner,
                    retention_runner=retention_runner,
                    snapshot_presence_checker=snapshot_presence_checker,
                )
                with session_factory() as db:
                    run = db.scalar(select(GlobalPostgreSQLBackupRun).where(
                        GlobalPostgreSQLBackupRun.scheduled_day == observed_at.date(),
                    ))
                    if run is not None:
                        run_id, run_status, run_error = run.id, run.status, run.error_code
                    else:
                        run_id, run_status, run_error = None, None, None

                if scheduled_ran and run_status == "validated" and run_id is not None:
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="validated",
                        backup_run_id=run_id,
                    )
                elif scheduled_ran and run_status == "failed":
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="failed",
                        backup_run_id=run_id,
                        error_code=run_error,
                    )
                elif run_status in {"running", "unknown"}:
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="unknown",
                        backup_run_id=run_id,
                        error_code="daily_backup_already_uncertain",
                    )
                else:
                    error_code = (
                        "daily_backup_already_completed"
                        if run_status == "validated"
                        else "daily_backup_unavailable"
                    )
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="unavailable",
                        backup_run_id=run_id,
                        error_code=error_code,
                    )
                return True

            if action == "verify_latest":
                with session_factory() as db:
                    run = db.scalar(
                        select(GlobalPostgreSQLBackupRun)
                        .where(
                            GlobalPostgreSQLBackupRun.status == "validated",
                            GlobalPostgreSQLBackupRun.verified.is_(True),
                            GlobalPostgreSQLBackupRun.snapshot_id.is_not(None),
                            GlobalPostgreSQLBackupRun.dump_size_bytes > 0,
                        )
                        .order_by(GlobalPostgreSQLBackupRun.scheduled_day.desc())
                        .limit(1)
                    )
                    run_values = (
                        (run.id, run.snapshot_id, run.dump_size_bytes)
                        if run is not None else None
                    )
                if run_values is None:
                    _finish_backup_operation(
                        session_factory,
                        operation_id=operation_id,
                        instant=_as_utc(clock()),
                        status="unavailable",
                        error_code="snapshot_unavailable",
                    )
                    return True
                run_id, snapshot_id, dump_size_bytes = run_values
                config = config_loader()
                receipt = verification_runner(config, snapshot_id, dump_size_bytes)
                if (
                    receipt.verified is not True
                    or receipt.snapshot_id != snapshot_id
                    or receipt.dump_size_bytes != dump_size_bytes
                ):
                    raise GlobalPostgreSQLBackupError("snapshot_readback_failed")
                _finish_backup_operation(
                    session_factory,
                    operation_id=operation_id,
                    instant=_as_utc(clock()),
                    status="validated",
                    backup_run_id=run_id,
                )
                return True

            _finish_backup_operation(
                session_factory,
                operation_id=operation_id,
                instant=_as_utc(clock()),
                status="unavailable",
                error_code="operation_failed",
            )
            return True
    except GlobalPostgreSQLBackupError as exc:
        if operation_id is not None:
            _finish_backup_operation(
                session_factory,
                operation_id=operation_id,
                instant=_as_utc(clock()),
                status="failed",
                error_code=exc.code,
            )
            return True
        _LOGGER.warning("Global PostgreSQL backup operation could not be processed.")
        return recovered_count > 0
    except SQLAlchemyError:
        _LOGGER.warning("Global PostgreSQL backup operation could not claim or persist state.")
        return recovered_count > 0
    except Exception:  # noqa: BLE001 - unexpected worker failure leaves no asserted success
        if operation_id is not None:
            _finish_backup_operation(
                session_factory,
                operation_id=operation_id,
                instant=_as_utc(clock()),
                status="unknown",
                error_code="operation_failed",
            )
            return True
        _LOGGER.warning("Global PostgreSQL backup operation could not be processed.")
        return recovered_count > 0


def _backup_run_summary(run: GlobalPostgreSQLBackupRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "status": run.status,
        "scheduled_day": run.scheduled_day.isoformat(),
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "snapshot_id": run.snapshot_id,
        "dump_size_bytes": run.dump_size_bytes,
        "duration_ms": run.duration_ms,
        "verified": run.verified,
        "retention_status": run.retention_status,
        "error_code": run.error_code,
    }


def _read_global_postgresql_backup_status(db: Session) -> dict[str, Any]:
    latest = db.scalar(
        select(GlobalPostgreSQLBackupRun)
        .order_by(GlobalPostgreSQLBackupRun.scheduled_day.desc())
        .limit(1)
    )
    last_validated = db.scalar(
        select(GlobalPostgreSQLBackupRun)
        .where(
            GlobalPostgreSQLBackupRun.status == "validated",
            GlobalPostgreSQLBackupRun.verified.is_(True),
            GlobalPostgreSQLBackupRun.snapshot_id.is_not(None),
            GlobalPostgreSQLBackupRun.finished_at.is_not(None),
            GlobalPostgreSQLBackupRun.dump_size_bytes > 0,
        )
        .order_by(GlobalPostgreSQLBackupRun.scheduled_day.desc())
        .limit(1)
    )
    latest_summary = _backup_run_summary(latest) or {
        "status": "unknown",
        "scheduled_day": None,
        "started_at": None,
        "finished_at": None,
        "snapshot_id": None,
        "dump_size_bytes": None,
        "duration_ms": None,
        "verified": False,
        "retention_status": "unknown",
        "error_code": None,
    }
    return {**latest_summary, "last_validated": _backup_run_summary(last_validated)}


def read_global_postgresql_backup_status(
    *, db: Session | None = None, session_factory=SessionLocal
) -> dict[str, Any]:
    """Lê recibos locais; deliberadamente não executa nem consulta Restic/Rclone."""
    if db is not None:
        return _read_global_postgresql_backup_status(db)
    with session_factory() as session:
        return _read_global_postgresql_backup_status(session)
