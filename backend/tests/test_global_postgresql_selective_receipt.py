import pytest

from app.global_postgresql_selective_receipt import persist_selective_receipt


@pytest.mark.parametrize(
    "change",
    [
        {"database_cleanup": "unknown"},
        {"isolator_cleanup": "unknown"},
        {"workflow_run_id": 99},
        {"workflow_attempt": True},
        {"workflow_sha": "b" * 40},
        {"snapshot_id": "bad"},
        {"archive_sha256": "bad"},
        {"extra": "field"},
    ],
)
def test_invalid_selective_receipt_never_reads_or_writes_database(change):
    receipt = {
        "operation_id": "7fc402e2-de81-49ce-a20d-8524c054d4e6",
        "workflow_run_id": 12,
        "workflow_attempt": 1,
        "workflow_sha": "a" * 40,
        "snapshot_id": "c" * 64,
        "archive_sha256": "d" * 64,
        "database_cleanup": "verified",
        "isolator_cleanup": "verified",
    }
    with pytest.raises(ValueError, match="selective_receipt_invalid"):
        persist_selective_receipt(None, receipt | change, run_id=12, attempt=1, sha="a" * 40)


def test_selective_receipt_persists_replays_and_rejects_conflict():
    import uuid
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.auth import AdminUser, Base, GlobalPostgreSQLBackupOperation, GlobalPostgreSQLBackupRun

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    instant = datetime(2026, 11, 30, tzinfo=UTC)
    with Session(engine) as db:
        actor = AdminUser(
            email="receipt@example.test", password_hash="fixture", email_verified=True
        )
        db.add(actor)
        db.flush()
        backup = GlobalPostgreSQLBackupRun(
            scheduled_day=instant.date(),
            started_at=instant,
            finished_at=instant,
            status="validated",
            verified=True,
            snapshot_id="c" * 64,
            dump_size_bytes=100,
        )
        db.add(backup)
        operation = GlobalPostgreSQLBackupOperation(
            actor_admin_id=actor.id,
            action="prepare_restore",
            status="running",
            started_at=instant,
            idempotency_key=uuid.uuid4(),
            workflow_run_id=12,
            workflow_run_attempt=1,
            selective_tenant_id=uuid.uuid4(),
            selective_snapshot_id="c" * 64,
            selective_workflow_sha="a" * 40,
        )
        db.add(operation)
        db.commit()
        receipt = {
            "operation_id": str(operation.id),
            "workflow_run_id": 12,
            "workflow_attempt": 1,
            "workflow_sha": "a" * 40,
            "snapshot_id": "c" * 64,
            "archive_sha256": "d" * 64,
            "database_cleanup": "verified",
            "isolator_cleanup": "verified",
        }
        assert persist_selective_receipt(db, receipt, run_id=12, attempt=1, sha="a" * 40)
        db.commit()
        db.refresh(operation)
        assert operation.status == "validated" and operation.backup_run_id == backup.id
        from app.global_postgresql_backup_operations import (
            global_postgresql_restore_source,
            operation_payload,
        )

        assert operation_payload(operation)["status"] == "validated"
        assert operation_payload(operation)["selective_restore_receipt"] == receipt
        assert global_postgresql_restore_source(db, observed_at=instant)["state"] == "unknown"
        original_json = operation.restore_receipt_json
        operation.restore_receipt_json = original_json.replace("d" * 64, "e" * 64)
        assert operation_payload(operation)["status"] == "unknown"
        operation.restore_receipt_json = original_json

        previous = (
            operation.restore_receipt_json,
            operation.restore_receipt_sha256,
            operation.finished_at,
        )
        assert persist_selective_receipt(db, receipt, run_id=12, attempt=1, sha="a" * 40) is False
        with pytest.raises(ValueError, match="selective_receipt_conflict"):
            persist_selective_receipt(
                db, receipt | {"archive_sha256": "e" * 64}, run_id=12, attempt=1, sha="a" * 40
            )
        db.rollback()
        db.refresh(operation)
        assert previous == (
            operation.restore_receipt_json,
            operation.restore_receipt_sha256,
            operation.finished_at,
        )
    engine.dispose()
