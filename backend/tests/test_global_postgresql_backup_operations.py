from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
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
from app.global_postgresql_backup_dispatch import GitHubAppDispatchError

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


def test_prepare_restore_without_github_app_configuration_is_unavailable(operation_store):
    engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="prepare_restore")

    def missing_dispatch_config(_operation_id):
        raise GitHubAppDispatchError("unavailable", "github_app_unavailable")

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        restore_dispatcher=missing_dispatch_config,
        lock_provider=available_lock,
    )

    operation = read_operation(factory, operation_id)
    assert processed is True
    assert (operation.status, operation.error_code) == ("unavailable", "github_app_unavailable")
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

    second_cycle = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        config_loader=lambda: pytest.fail("unknown operation must not be retried"),
        lock_provider=available_lock,
    )

    operation_after_second_cycle = read_operation(factory, interrupted_id)
    assert second_cycle is False
    assert (operation_after_second_cycle.status, operation_after_second_cycle.error_code) == (
        "unknown",
        "operation_interrupted",
    )
    assert operation_after_second_cycle.finished_at.replace(tzinfo=UTC) == INSTANT


def test_claim_uses_requested_compare_and_set_once(operation_store):
    _engine, factory, owner_id = operation_store
    operation_id = add_operation(factory, owner_id, action="verify_latest")

    first = scheduler._claim_next_backup_operation(factory, instant=INSTANT)
    second = scheduler._claim_next_backup_operation(factory, instant=INSTANT)

    operation = read_operation(factory, operation_id)
    assert first == operation_id
    assert second is None
    assert operation.status == "running"


def test_claim_lost_compare_and_set_race_does_not_report_claim_success():
    operation_id = uuid4()

    class LostRaceSession:
        committed = False
        rollback_count = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalar(self, _statement):
            return SimpleNamespace(id=operation_id)

        def execute(self, statement):
            compiled = statement.compile()
            assert "global_postgresql_backup_operation.status" in str(compiled)
            assert "requested" in compiled.params.values()
            return SimpleNamespace(rowcount=0)

        def rollback(self):
            self.rollback_count += 1

        def commit(self):
            self.committed = True

    session = LostRaceSession()

    assert scheduler._claim_next_backup_operation(lambda: session, instant=INSTANT) is None
    assert session.rollback_count == 1
    assert session.committed is False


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


def _restore_receipt_for_projection() -> dict[str, object]:
    return {
        "run_id": "918273645",
        "attempt": "1",
        "sha": "b" * 40,
        "status": "validated",
        "error_code": "",
        "snapshot_id": "aabbccddeeff0011",
        "snapshot_created_at_utc": "2026-11-30T11:00:00.000Z",
        "archive_sha256": "a" * 64,
        "archive_size_bytes": 12345,
        "target_identity": "pyp-global-pg-restore-918273645-1",
        "started_at_utc": "2026-11-30T11:01:00.000Z",
        "completed_at_utc": "2026-11-30T11:02:00.000Z",
        "duration_ms": 60000,
        "postgres_version": "17.11",
        "schema_head": "20261130_0130",
        "cleanup": "verified",
    }


def test_operation_payload_exposes_only_hash_verified_restore_projection():
    import hashlib
    import json

    from app.global_postgresql_backup_operations import operation_payload

    receipt = _restore_receipt_for_projection()
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    operation = SimpleNamespace(
        id=uuid4(),
        selective_tenant_id=None,
        action="prepare_restore",
        status="validated",
        previous_operation_id=None,
        backup_run_id=uuid4(),
        error_code=None,
        created_at=INSTANT,
        started_at=INSTANT,
        finished_at=INSTANT,
        workflow_run_id=int(receipt["run_id"]),
        workflow_run_attempt=int(receipt["attempt"]),
        restore_receipt_json=canonical,
        restore_receipt_sha256=hashlib.sha256(canonical.encode()).hexdigest(),
    )

    payload = operation_payload(operation)
    assert payload["restore_receipt"] == receipt
    assert "restore_receipt_json" not in payload
    assert "restore_receipt_sha256" not in payload


def test_operation_payload_hides_absent_tampered_and_non_restore_receipts():
    import hashlib
    import json

    from app.global_postgresql_backup_operations import operation_payload

    receipt = _restore_receipt_for_projection()
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    operation = SimpleNamespace(
        selective_tenant_id=None,
        id=uuid4(), action="prepare_restore", status="unknown", previous_operation_id=None,
        backup_run_id=None, error_code="restore_callback_receipt_invalid", created_at=INSTANT,
        started_at=INSTANT, finished_at=INSTANT, restore_receipt_json=canonical,
        restore_receipt_sha256="f" * 64,
    )
    assert operation_payload(operation)["restore_receipt"] is None

    operation.restore_receipt_sha256 = hashlib.sha256(canonical.encode()).hexdigest()
    operation.action = "verify_latest"
    assert operation_payload(operation)["restore_receipt"] is None



def _seed_restore_source(
    factory,
    owner_id,
    *,
    status="validated",
    receipt_hash_valid=True,
    linked_workflow_run_id=None,
    linked_workflow_run_attempt=None,
):
    import hashlib
    import json

    receipt = _restore_receipt_for_projection()
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    with factory() as db:
        run = GlobalPostgreSQLBackupRun(
            scheduled_day=date(2026, 11, 30),
            status="validated",
            started_at=INSTANT,
            finished_at=INSTANT,
            snapshot_id=receipt["snapshot_id"],
            dump_size_bytes=receipt["archive_size_bytes"],
            duration_ms=60_000,
            verified=True,
            retention_status="complete",
        )
        db.add(run)
        db.flush()
        operation = GlobalPostgreSQLBackupOperation(
            actor_admin_id=owner_id,
            action="prepare_restore",
            idempotency_key=uuid4(),
            backup_run_id=run.id if status == "validated" else None,
            workflow_run_id=(
                int(receipt["run_id"])
                if linked_workflow_run_id is None else linked_workflow_run_id
            ),
            workflow_run_attempt=(
                int(receipt["attempt"])
                if linked_workflow_run_attempt is None else linked_workflow_run_attempt
            ),
            restore_receipt_json=canonical,
            restore_receipt_sha256=(
                hashlib.sha256(canonical.encode()).hexdigest()
                if receipt_hash_valid else "f" * 64
            ),
            status=status,
            error_code=None if status == "validated" else "restore_result_unknown",
            created_at=INSTANT,
            updated_at=INSTANT,
            started_at=INSTANT,
            finished_at=INSTANT,
        )
        db.add(operation)
        db.commit()
        return operation.id


def test_global_postgresql_restore_source_is_unknown_without_local_receipt(operation_store):
    from app.global_postgresql_backup_operations import global_postgresql_restore_source

    _engine, factory, _owner_id = operation_store
    with factory() as db:
        source = global_postgresql_restore_source(db, observed_at=INSTANT)

    assert source["state"] == source["availability"] == "unknown"
    assert source["source"] is None
    assert source["reason"] == "restore_receipt_not_available"
    assert "snapshot_id" not in source


def test_global_postgresql_restore_source_projects_only_validated_local_receipt(operation_store):
    from app.global_postgresql_backup_operations import global_postgresql_restore_source

    _engine, factory, owner_id = operation_store
    _seed_restore_source(factory, owner_id)
    with factory() as db:
        source = global_postgresql_restore_source(
            db, observed_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
        )

    assert source["state"] == source["availability"] == "validated"
    assert source["source"] == "application_database.global_postgresql_backup_operation"
    assert source["scope"] == "platform_owner"
    assert source["snapshot_id"] == "aabbccddeeff0011"
    assert source["archive_sha256"] == "a" * 64
    assert source["archive_size_bytes"] == 12345
    assert source["target_identity"] == "pyp-global-pg-restore-918273645-1"
    assert source["workflow_run_id"] == "918273645"
    assert source["workflow_run_attempt"] == "1"
    assert source["cleanup"] == "verified"


def test_global_postgresql_restore_source_rejects_receipt_not_bound_to_ledger_run(
    operation_store,
):
    from app.global_postgresql_backup_operations import (
        global_postgresql_restore_source,
        operation_payload,
    )

    _engine, factory, owner_id = operation_store
    operation_id = _seed_restore_source(
        factory,
        owner_id,
        linked_workflow_run_id=918273646,
        linked_workflow_run_attempt=1,
    )
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        source = global_postgresql_restore_source(db, observed_at=INSTANT)
        payload = operation_payload(operation)

    assert source["state"] == source["availability"] == "unknown"
    assert source["reason"] == "restore_receipt_not_validated"
    assert "snapshot_id" not in source
    assert payload["status"] == "unknown"
    assert payload["restore_receipt"] is None


def test_global_postgresql_restore_source_hides_snapshot_for_uncertain_or_tampered_receipt(operation_store):
    from app.global_postgresql_backup_operations import global_postgresql_restore_source

    _engine, factory, owner_id = operation_store
    operation_id = _seed_restore_source(factory, owner_id, status="unknown")
    with factory() as db:
        uncertain = global_postgresql_restore_source(db, observed_at=INSTANT)
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        operation.restore_receipt_sha256 = "f" * 64
        db.commit()
        tampered = global_postgresql_restore_source(db, observed_at=INSTANT)

    assert uncertain["state"] == "unknown"
    assert uncertain["source"] == "application_database.global_postgresql_backup_operation"
    assert uncertain["reason"] == "restore_receipt_not_validated"
    assert "snapshot_id" not in uncertain and "archive_sha256" not in uncertain
    assert tampered["state"] == "unknown"
    assert tampered["source"] is None
    assert "snapshot_id" not in tampered and "archive_sha256" not in tampered


def test_global_postgresql_restore_source_sanitizes_local_ledger_read_failure():
    from sqlalchemy.exc import OperationalError

    from app.global_postgresql_backup_operations import global_postgresql_restore_source

    class UnavailableLedger:
        def scalar(self, _query):
            raise OperationalError("select", {}, RuntimeError("synthetic"))

    source = global_postgresql_restore_source(UnavailableLedger(), observed_at=INSTANT)
    assert source["state"] == source["availability"] == "unavailable"
    assert source["source"] is None
    assert source["reason"] == "local_ledger_unavailable"
    assert "snapshot_id" not in source
