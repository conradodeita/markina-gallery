from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app import global_postgresql_backup_scheduler as scheduler
from app.auth import AdminUser, Base, GlobalPostgreSQLBackupOperation, GlobalPostgreSQLBackupRun
from app.global_postgresql_backup import (
    GlobalPostgreSQLBackupConfig,
    GlobalPostgreSQLBackupError,
    GlobalPostgreSQLBackupReceipt,
    GlobalPostgreSQLBackupRetentionReceipt,
)

INSTANT = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


@pytest.fixture
def operation_store():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        owner = AdminUser(
            email=f"owner-{uuid4()}@example.test",
            password_hash="synthetic-hash",
            totp_secret="synthetic-totp",
            email_verified=True,
        )
        db.add(owner)
        db.commit()
        owner_id = owner.id
    try:
        yield engine, factory, owner_id
    finally:
        engine.dispose()


@contextmanager
def available_lock(_engine):
    yield True


def add_operation(factory, owner_id, *, action, status="requested", **values):
    with factory() as db:
        operation = GlobalPostgreSQLBackupOperation(
            actor_admin_id=owner_id,
            action=action,
            idempotency_key=uuid4(),
            status=status,
            **values,
        )
        db.add(operation)
        db.commit()
        return operation.id


def read_operation(factory, operation_id):
    with factory() as db:
        return db.get(GlobalPostgreSQLBackupOperation, operation_id)


def test_prepare_restore_without_fixed_isolated_target_is_unavailable_without_runner(operation_store):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="prepare_restore")

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("unavailable", "isolated_target_unavailable")
    assert operation.started_at.replace(tzinfo=UTC) == INSTANT
    assert operation.finished_at.replace(tzinfo=UTC) == INSTANT
    assert operation.backup_run_id is None


def test_worker_recovers_interrupted_operation_as_unknown_and_does_not_retry_it(operation_store):
    engine, factory, owner_id = operation_store
    interrupted_id = add_operation(
        factory,
        owner_id,
        action="verify_latest",
        status="running",
        started_at=INSTANT,
    )
    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        lock_provider=available_lock,
    )

    operation = read_operation(factory, interrupted_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("unknown", "operation_interrupted")
    assert operation.finished_at.replace(tzinfo=UTC) == INSTANT


def test_claim_uses_requested_compare_and_set_once(operation_store):
    _engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="verify_latest")

    first = scheduler._claim_next_backup_operation(factory, instant=INSTANT)
    second = scheduler._claim_next_backup_operation(factory, instant=INSTANT)

    operation = read_operation(factory, operation_id)
    assert first == operation_id
    assert second is None
    assert operation.status == "running"


def test_create_backup_reuses_daily_lock_run_and_links_verified_receipt(
    operation_store,
):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="create_backup")
    config = GlobalPostgreSQLBackupConfig(
        repository="rclone:synthetic:global",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("repository"),
    )
    backup_calls = []

    def backup_runner(database_url, received_config):
        backup_calls.append((database_url, received_config))
        return GlobalPostgreSQLBackupReceipt("a" * 32, 4096, True)

    def retention_runner(_config, snapshot_id):
        return GlobalPostgreSQLBackupRetentionReceipt(snapshot_id, 0)

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        enabled=True,
        instant=INSTANT,
        clock=lambda: INSTANT,
        config_loader=lambda: config,
        database_url_loader=lambda: "postgresql://synthetic/source",
        backup_runner=backup_runner,
        retention_runner=retention_runner,
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    with factory() as db:
        run = db.scalar(
            select(GlobalPostgreSQLBackupRun).where(
                GlobalPostgreSQLBackupRun.scheduled_day == date(2026, 11, 28),
            )
        )
    assert processed is True
    assert len(backup_calls) == 1
    assert (operation.status, operation.error_code) == ("validated", None)
    assert operation.backup_run_id == run.id
    assert (run.status, run.verified, run.retention_status) == ("validated", True, "complete")


def test_create_backup_respects_closed_feature_gate_without_runner(operation_store, monkeypatch):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="create_backup")
    monkeypatch.setenv("GLOBAL_POSTGRESQL_BACKUP_ENABLED", "false")
    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        enabled=False,
        instant=INSTANT,
        lock_provider=available_lock,
        backup_runner=lambda *_args: pytest.fail("feature gate is closed"),
    )
    operation = read_operation(factory, operation_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("unavailable", "backup_disabled")


def test_verify_latest_readback_must_match_local_receipt(operation_store):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="verify_latest")
    backup_run = GlobalPostgreSQLBackupRun(
        scheduled_day=date(2026, 11, 27),
        status="validated",
        started_at=INSTANT,
        finished_at=INSTANT,
        verified=True,
        snapshot_id="b" * 32,
        dump_size_bytes=2048,
        retention_status="complete",
    )
    with factory() as db:
        db.add(backup_run)
        db.commit()
        backup_run_id = backup_run.id
    verification_calls = []
    config = GlobalPostgreSQLBackupConfig(
        repository="rclone:synthetic:global",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("repository"),
    )

    def verify(_config, snapshot_id, expected_size):
        verification_calls.append((snapshot_id, expected_size))
        return GlobalPostgreSQLBackupReceipt(snapshot_id, expected_size, True)

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        config_loader=lambda: config,
        verification_runner=verify,
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    assert processed is True
    assert verification_calls == [("b" * 32, 2048)]
    assert (operation.status, operation.error_code) == ("validated", None)
    assert operation.backup_run_id == backup_run_id


def test_verify_latest_readback_mismatch_is_failed_not_success(operation_store):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="verify_latest")
    with factory() as db:
        db.add(GlobalPostgreSQLBackupRun(
            scheduled_day=date(2026, 11, 27),
            status="validated",
            started_at=INSTANT,
            finished_at=INSTANT,
            verified=True,
            snapshot_id="c" * 32,
            dump_size_bytes=2048,
            retention_status="complete",
        ))
        db.commit()
    config = GlobalPostgreSQLBackupConfig(
        repository="rclone:synthetic:global",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("repository"),
    )

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        config_loader=lambda: config,
        verification_runner=lambda _config, snapshot_id, _size: GlobalPostgreSQLBackupReceipt(
            snapshot_id, 2049, True,
        ),
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("failed", "snapshot_readback_failed")


def test_verification_error_detail_is_replaced_by_static_code(operation_store):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="verify_latest")
    with factory() as db:
        db.add(GlobalPostgreSQLBackupRun(
            scheduled_day=date(2026, 11, 27),
            status="validated",
            started_at=INSTANT,
            finished_at=INSTANT,
            verified=True,
            snapshot_id="d" * 32,
            dump_size_bytes=2048,
            retention_status="complete",
        ))
        db.commit()
    config = GlobalPostgreSQLBackupConfig(
        repository="rclone:synthetic:global",
        restic_password_file=Path("password"),
        rclone_config_file=Path("rclone.conf"),
        repository_root=Path("repository"),
    )

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        config_loader=lambda: config,
        verification_runner=lambda *_args: (_ for _ in ()).throw(
            GlobalPostgreSQLBackupError("secret/private-path")
        ),
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("failed", "operation_failed")
    assert "secret/private-path" not in repr(operation.__dict__)
