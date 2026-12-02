"""Fila global e checkpoints do worker de arquivo frio."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.auth import (
    Base,
    MediaArchiveCoordinator,
    MediaArchiveCycle,
    MediaArchiveEvent,
    MediaArchiveOperation,
    MediaArchiveProviderBinding,
    MediaArchiveProviderCredentialRef,
    ParentGallery,
    PhotoFolder,
    Tenant,
)
from app.folder_access import folder_media_is_local
from app.media_archive_worker import (
    MediaArchiveTransitionError,
    begin_archive_cleanup,
    checkpoint_operation,
    claim_next_operation,
    complete_archive_operation,
    fail_operation,
)
from tests.test_photographer_onboarding_migration import _config, _demo_helpers
from tests.test_tenant_credit_purchase_postgres import postgres_schema as _postgres_schema

postgres_schema = _postgres_schema

_AT = datetime(2026, 11, 9, 12, 0, tzinfo=UTC)


def _engine_with_runtime_schema():
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine


def _seed(engine, operations):
    tenant_id, parent_id = uuid4(), uuid4()
    rows = []
    with Session(engine, expire_on_commit=False) as db:
        db.add(Tenant(id=tenant_id))
        db.flush()
        db.add(ParentGallery(
            id=parent_id, tenant_id=tenant_id, name="Galeria sintética",
        ))
        db.flush()
        for index, item in enumerate(operations):
            folder_id, cycle_id, operation_id = uuid4(), uuid4(), uuid4()
            db.add(PhotoFolder(
                id=folder_id, tenant_id=tenant_id, parent_gallery_id=parent_id,
                name=f"Pasta {index + 1}", position=index + 1,
                purpose="content", status="released",
                released_at=_AT - timedelta(days=60), access_duration_days=30,
                access_expires_at=_AT - timedelta(days=31),
            ))
            rows.append((folder_id, cycle_id, operation_id, item, index))
        db.flush()
        if db.get(MediaArchiveCoordinator, 1) is None:
            db.add(MediaArchiveCoordinator(id=1))
        for folder_id, cycle_id, operation_id, item, _index in rows:
            operation_type = item["type"]
            db.add(MediaArchiveCycle(
                id=cycle_id,
                tenant_id=tenant_id,
                parent_gallery_id=parent_id,
                folder_id=folder_id,
                cycle_number=1,
                state=("archiving" if operation_type == "archive" else
                       "deleting" if operation_type == "delete_remote" else "restoring"),
            ))
            db.add(MediaArchiveOperation(
                id=operation_id,
                tenant_id=tenant_id,
                cycle_id=cycle_id,
                operation_type=operation_type,
                status=item.get("status", "queued"),
                stage=item.get("stage"),
                idempotency_key=f"worker-test-{operation_id}",
                actor_type="system",
                attempts=item.get("attempts", 0),
                created_at=item["created_at"],
                lease_token=item.get("lease_token"),
                lease_expires_at=item.get("lease_expires_at"),
            ))
        db.commit()
    return tenant_id, rows


def test_claim_prefers_oldest_restore_then_fifo_and_holds_global_lease():
    engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=10)},
        {"type": "restore", "created_at": _AT - timedelta(minutes=5)},
        {"type": "restore", "created_at": _AT - timedelta(minutes=2)},
    ])
    expected_id = rows[1][2]
    with Session(engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT)
        assert claim and claim.operation_id == expected_id
        assert claim_next_operation(db, at=_AT + timedelta(seconds=1)) is None
    engine.dispose()


def test_claim_prioritizes_restore_then_cold_media_deletion_then_archive():
    restore_engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(restore_engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=10)},
        {"type": "delete_remote", "created_at": _AT - timedelta(minutes=5)},
        {"type": "restore", "created_at": _AT - timedelta(minutes=1)},
    ])
    with Session(restore_engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT)
        assert claim and claim.operation_id == rows[2][2]
    restore_engine.dispose()

    deletion_engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(deletion_engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=10)},
        {"type": "delete_remote", "created_at": _AT - timedelta(minutes=5)},
    ])
    with Session(deletion_engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT)
        assert claim and claim.operation_id == rows[1][2]
    deletion_engine.dispose()


def test_provider_filtered_claim_skips_unbound_job_and_keeps_priority_order():
    engine = _engine_with_runtime_schema()
    _tenant_id, rows = _seed(engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=10)},
        {"type": "restore", "created_at": _AT - timedelta(minutes=5)},
        {"type": "delete_remote", "created_at": _AT - timedelta(minutes=8)},
        {"type": "restore", "created_at": _AT - timedelta(minutes=2)},
    ])
    with Session(engine, expire_on_commit=False) as db:
        tenant_id = db.scalar(sa.select(MediaArchiveCycle.tenant_id).where(
            MediaArchiveCycle.id == rows[0][1],
        ))
        provider = MediaArchiveProviderBinding(
            tenant_id=tenant_id,
            provider_kind="rclone_crypt",
            provider_identity_fingerprint="a" * 64,
            fingerprint_key_version=1,
            destination_identity="synthetic-local-root:worker-claim",
            status="active",
        )
        db.add(provider)
        db.flush()
        db.add(MediaArchiveProviderCredentialRef(
            tenant_id=provider.tenant_id,
            provider_id=provider.id,
            credential_version=1,
            secret_ref="synthetic-secret-ref://worker-claim/v1",
            status="current",
        ))
        for index in (0, 1, 3):
            cycle = db.get(MediaArchiveCycle, rows[index][1])
            operation = db.get(MediaArchiveOperation, rows[index][2])
            cycle.provider_id = provider.id
            operation.details = {"provider_id": str(provider.id)}
            if operation.operation_type == "restore":
                cycle.manifest_version = 2
                cycle.manifest_sha256 = "b" * 64
        db.commit()
        provider_id = provider.id

    with Session(engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT, eligible_provider_ids={provider_id})
        assert claim and claim.operation_id == rows[1][2]
        unbound = db.get(MediaArchiveOperation, rows[2][2])
        assert (unbound.status, unbound.attempts, unbound.lease_token) == ("queued", 0, None)
        archive = db.get(MediaArchiveOperation, rows[0][2])
        assert (archive.status, archive.attempts) == ("queued", 0)
        newer_restore = db.get(MediaArchiveOperation, rows[3][2])
        assert (newer_restore.status, newer_restore.attempts, newer_restore.lease_token) == (
            "queued", 0, None,
        )
    engine.dispose()


def test_expired_provider_lease_without_binding_is_preserved_and_warned(caplog):
    engine = _engine_with_runtime_schema()
    _tenant_id, rows = _seed(engine, [
        {"type": "restore", "created_at": _AT - timedelta(minutes=1)},
        {"type": "archive", "created_at": _AT - timedelta(seconds=30)},
    ])
    operation_id = rows[0][2]
    with Session(engine, expire_on_commit=False) as db:
        original = claim_next_operation(db, at=_AT, lease_seconds=1)
        assert original and original.operation_id == operation_id
    with Session(engine, expire_on_commit=False) as db:
        operation = db.get(MediaArchiveOperation, operation_id)
        candidate = db.get(MediaArchiveOperation, rows[1][2])
        candidate_cycle = db.get(MediaArchiveCycle, rows[1][1])
        coordinator = db.get(MediaArchiveCoordinator, 1)
        provider = MediaArchiveProviderBinding(
            tenant_id=candidate.tenant_id,
            provider_kind="rclone_crypt",
            provider_identity_fingerprint="c" * 64,
            fingerprint_key_version=1,
            destination_identity="synthetic-local-root:eligible-next-cycle",
            status="active",
        )
        db.add(provider)
        db.flush()
        db.add(MediaArchiveProviderCredentialRef(
            tenant_id=candidate.tenant_id,
            provider_id=provider.id,
            credential_version=1,
            secret_ref="synthetic-secret-ref://eligible-next-cycle/v1",
            status="current",
        ))
        candidate_cycle.provider_id = provider.id
        candidate.details = {"provider_id": str(provider.id)}
        other_tenant_id, other_gallery_id = uuid4(), uuid4()
        other_folder_id, other_cycle_id, other_operation_id = uuid4(), uuid4(), uuid4()
        db.add(Tenant(id=other_tenant_id))
        db.flush()
        db.add(ParentGallery(
            id=other_gallery_id, tenant_id=other_tenant_id, name="Outra galeria sintética",
        ))
        db.add(PhotoFolder(
            id=other_folder_id,
            tenant_id=other_tenant_id,
            parent_gallery_id=other_gallery_id,
            name="Outra pasta sintética",
            position=1,
            purpose="content",
            status="released",
            released_at=_AT - timedelta(days=60),
            access_duration_days=30,
            access_expires_at=_AT - timedelta(days=31),
        ))
        db.flush()
        other_cycle = MediaArchiveCycle(
            id=other_cycle_id,
            tenant_id=other_tenant_id,
            parent_gallery_id=other_gallery_id,
            folder_id=other_folder_id,
            cycle_number=1,
            state="archiving",
        )
        other_operation = MediaArchiveOperation(
            id=other_operation_id,
            tenant_id=other_tenant_id,
            cycle_id=other_cycle_id,
            operation_type="archive",
            status="queued",
            idempotency_key="synthetic-cross-tenant-archive",
            actor_type="system",
            created_at=_AT - timedelta(seconds=10),
        )
        other_provider = MediaArchiveProviderBinding(
            tenant_id=other_tenant_id,
            provider_kind="rclone_crypt",
            provider_identity_fingerprint="d" * 64,
            fingerprint_key_version=1,
            destination_identity="synthetic-local-root:other-tenant",
            status="active",
        )
        db.add_all([other_cycle, other_operation, other_provider])
        db.flush()
        other_cycle.provider_id = other_provider.id
        other_operation.details = {"provider_id": str(other_provider.id)}
        db.add(MediaArchiveProviderCredentialRef(
            tenant_id=other_tenant_id,
            provider_id=other_provider.id,
            credential_version=1,
            secret_ref="synthetic-secret-ref://other-tenant/v1",
            status="current",
        ))
        operation.details = {
            "secret_ref": "synthetic-secret-marker-not-for-log",
            "config_path": "synthetic-config-path-not-for-log",
        }
        operation.lease_expires_at = _AT - timedelta(seconds=1)
        coordinator.lease_expires_at = _AT - timedelta(seconds=1)
        db.commit()

    with Session(engine, expire_on_commit=False) as db:
        with caplog.at_level(logging.WARNING, logger="app.media_archive_worker"):
            assert claim_next_operation(
                db,
                at=_AT + timedelta(seconds=1),
                eligible_provider_ids={provider.id, other_provider.id},
            ) is None
        operation = db.get(MediaArchiveOperation, operation_id)
        candidate = db.get(MediaArchiveOperation, rows[1][2])
        other_candidate = db.get(MediaArchiveOperation, other_operation_id)
        coordinator = db.get(MediaArchiveCoordinator, 1)
        assert (operation.status, operation.attempts, operation.lease_token) == (
            "processing", 1, original.lease_token,
        )
        assert coordinator.active_operation_id == operation_id
        assert coordinator.lease_token == original.lease_token
        assert (candidate.status, candidate.attempts, candidate.lease_token) == (
            "queued", 0, None,
        )
        assert (other_candidate.status, other_candidate.attempts, other_candidate.lease_token) == (
            "queued", 0, None,
        )
    warning_records = [
        record for record in caplog.records
        if record.name == "app.media_archive_worker"
    ]
    assert len(warning_records) == 1
    warning = warning_records[0].getMessage()
    assert warning == "media_archive_provider_lease_unavailable"
    for forbidden in (
        "synthetic-secret-marker-not-for-log",
        "synthetic-config-path-not-for-log",
        "synthetic-secret-ref://eligible-next-cycle/v1",
        "synthetic-local-root:eligible-next-cycle",
        "synthetic-secret-ref://other-tenant/v1",
        "synthetic-local-root:other-tenant",
        str(_tenant_id),
        str(other_tenant_id),
    ):
        assert forbidden not in warning
    engine.dispose()


def test_expired_global_lease_reclaims_same_operation_with_new_token():
    engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=1)},
    ])
    operation_id = rows[0][2]
    with Session(engine, expire_on_commit=False) as db:
        first = claim_next_operation(db, at=_AT)
        assert first and first.operation_id == operation_id
    with Session(engine, expire_on_commit=False) as db:
        operation = db.get(MediaArchiveOperation, operation_id)
        coordinator = db.get(MediaArchiveCoordinator, 1)
        operation.lease_expires_at = _AT - timedelta(seconds=1)
        coordinator.lease_expires_at = _AT - timedelta(seconds=1)
        db.commit()
    with Session(engine, expire_on_commit=False) as db:
        reclaimed = claim_next_operation(db, at=_AT + timedelta(seconds=1))
        assert reclaimed and reclaimed.operation_id == operation_id
        assert reclaimed.lease_token != first.lease_token
        assert db.get(MediaArchiveOperation, operation_id).attempts == 2
        assert db.scalar(sa.select(sa.func.count()).select_from(MediaArchiveEvent)) == 2
    engine.dispose()


@pytest.mark.parametrize("operation_type", ["archive", "restore", "delete_remote"])
def test_suspension_preserves_queued_operation_until_reactivation(operation_type):
    engine = _engine_with_runtime_schema()
    tenant_id, rows = _seed(engine, [{"type": operation_type, "created_at": _AT}])
    operation_id = rows[0][2]
    with Session(engine, expire_on_commit=False) as db:
        db.get(Tenant, tenant_id).status = "suspended"
        db.commit()
        assert claim_next_operation(db, at=_AT) is None
        operation = db.get(MediaArchiveOperation, operation_id)
        assert (operation.status, operation.attempts, operation.lease_token) == ("queued", 0, None)
        assert db.scalar(sa.select(sa.func.count()).select_from(MediaArchiveEvent)) == 0
        db.get(Tenant, tenant_id).status = "active"
        db.commit()
        claim = claim_next_operation(db, at=_AT)
        assert claim and claim.operation_id == operation_id
    engine.dispose()


def test_suspended_restore_does_not_block_queued_archive_for_another_tenant():
    engine = _engine_with_runtime_schema()
    suspended_id, paused_rows = _seed(engine, [{"type": "restore", "created_at": _AT}])
    active_id, active_rows = _seed(engine, [{
        "type": "archive", "created_at": _AT + timedelta(seconds=1),
    }])
    with Session(engine, expire_on_commit=False) as db:
        db.get(Tenant, suspended_id).status = "suspended"
        db.commit()
        claim = claim_next_operation(db, at=_AT + timedelta(seconds=2))
        assert claim and claim.tenant_id == active_id
        assert claim.operation_id == active_rows[0][2]
        paused = db.get(MediaArchiveOperation, paused_rows[0][2])
        assert (paused.status, paused.attempts, paused.lease_token) == ("queued", 0, None)
    engine.dispose()


def test_suspension_preserves_expired_global_lease_until_reactivation():
    engine = _engine_with_runtime_schema()
    tenant_id, rows = _seed(engine, [{"type": "archive", "created_at": _AT}])
    operation_id = rows[0][2]
    with Session(engine, expire_on_commit=False) as db:
        first = claim_next_operation(db, at=_AT, lease_seconds=1)
        assert first
        operation = db.get(MediaArchiveOperation, operation_id)
        operation.stage = "uploading"
        db.get(Tenant, tenant_id).status = "suspended"
        db.commit()
        assert claim_next_operation(db, at=_AT + timedelta(seconds=2)) is None
        db.refresh(operation)
        assert (operation.attempts, operation.stage, operation.lease_token) == (
            1, "uploading", first.lease_token,
        )
        assert db.get(MediaArchiveCoordinator, 1).active_operation_id == operation_id
        db.get(Tenant, tenant_id).status = "active"
        db.commit()
        resumed = claim_next_operation(db, at=_AT + timedelta(seconds=3))
        assert resumed and resumed.operation_id == operation_id
        assert resumed.lease_token != first.lease_token
        db.refresh(operation)
        assert (operation.attempts, operation.stage) == (2, "uploading")
    engine.dispose()


def test_unknown_remote_result_enters_reconciliation_and_is_not_reclaimed():
    engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=1)},
    ])
    operation_id, cycle_id = rows[0][2], rows[0][1]
    with Session(engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT)
        assert claim
        fail_operation(
            db,
            operation_id=operation_id,
            lease_token=claim.lease_token,
            outcome="unknown",
            error_code="remote_result_unknown",
            at=_AT + timedelta(seconds=1),
        )
    with Session(engine, expire_on_commit=False) as db:
        assert db.get(MediaArchiveOperation, operation_id).status == "reconciliation_required"
        assert db.get(MediaArchiveCycle, cycle_id).state == "reconciliation_required"
        assert claim_next_operation(db, at=_AT + timedelta(seconds=2)) is None
    engine.dispose()


def test_archive_completion_requires_verified_readback_and_local_cleanup():
    engine = _engine_with_runtime_schema()
    _tenant, rows = _seed(engine, [
        {"type": "archive", "created_at": _AT - timedelta(minutes=1)},
    ])
    operation_id, cycle_id = rows[0][2], rows[0][1]
    with Session(engine, expire_on_commit=False) as db:
        claim = claim_next_operation(db, at=_AT)
        assert claim
        with pytest.raises(MediaArchiveTransitionError):
            complete_archive_operation(
                db, operation_id=operation_id, lease_token=claim.lease_token,
                at=_AT + timedelta(seconds=1),
            )
        for offset, stage in enumerate((
            "snapshot", "uploading", "reading_back", "manifest_upload",
            "manifest_readback",
        ), start=1):
            details = {
                "readback_verified": True,
                "manifest_readback_verified": True,
                "verified_object_count": 0,
            } if stage == "manifest_readback" else None
            checkpoint_operation(
                db,
                operation_id=operation_id,
                lease_token=claim.lease_token,
                stage=stage,
                details_patch=details,
                at=_AT + timedelta(seconds=offset),
            )
        folder = db.get(PhotoFolder, rows[0][0])
        assert folder_media_is_local(db, folder)
        begin_archive_cleanup(
            db, operation_id=operation_id, lease_token=claim.lease_token,
            at=_AT + timedelta(seconds=8),
        )
        assert not folder_media_is_local(db, folder)
        operation = db.get(MediaArchiveOperation, operation_id)
        operation.details = {
            **operation.details,
            "local_cleanup_complete": True,
        }
        db.commit()
        complete_archive_operation(
            db, operation_id=operation_id, lease_token=claim.lease_token,
            at=_AT + timedelta(seconds=10),
        )
        assert db.get(MediaArchiveOperation, operation_id).status == "completed"
        assert db.get(MediaArchiveCycle, cycle_id).state == "archived"
        assert db.get(MediaArchiveCoordinator, 1).active_operation_id is None
    engine.dispose()


def test_postgres_two_workers_cannot_claim_two_transfers(postgres_schema, monkeypatch):
    engine = postgres_schema
    demo = _demo_helpers()
    demo.configure_synthetic_environment()
    config, scoped_url = _config(monkeypatch, engine)
    command.upgrade(config, "20261026_0090")
    demo.create_synthetic_owner(scoped_url)
    command.upgrade(config, "head")
    tenant_id, parent_id, folder_id = uuid4(), uuid4(), uuid4()
    cycle_id, operation_id = uuid4(), uuid4()
    with Session(engine, expire_on_commit=False) as db:
        db.add(Tenant(id=tenant_id))
        db.flush()
        db.add(ParentGallery(id=parent_id, tenant_id=tenant_id, name="Synthetic concurrency"))
        db.flush()
        db.add(PhotoFolder(id=folder_id, tenant_id=tenant_id,
                           parent_gallery_id=parent_id, name="Synthetic folder"))
        db.flush()
        db.add_all([
            MediaArchiveCycle(
                id=cycle_id, tenant_id=tenant_id, parent_gallery_id=parent_id,
                folder_id=folder_id, state="archiving",
            ),
            MediaArchiveOperation(
                id=operation_id, tenant_id=tenant_id, cycle_id=cycle_id,
                operation_type="archive", status="queued",
                idempotency_key="postgres-worker-concurrency",
                actor_type="system", created_at=_AT,
            ),
        ])
        db.commit()

    with Session(engine, expire_on_commit=False) as suspending_db:
        tenant = suspending_db.scalar(sa.select(Tenant).where(
            Tenant.id == tenant_id,
        ).with_for_update())
        tenant.status = "suspended"
        suspending_db.flush()
        with Session(engine) as claiming_db:
            assert claim_next_operation(claiming_db, at=_AT) is None
        suspending_db.commit()
    with Session(engine) as db:
        assert claim_next_operation(db, at=_AT) is None
        db.get(Tenant, tenant_id).status = "active"
        db.commit()

    barrier = Barrier(2)

    def claim_in_independent_session():
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            return claim_next_operation(db, at=_AT)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: claim_in_independent_session(), range(2)))
    assert sum(result is not None for result in results) == 1
    assert {result.operation_id for result in results if result} == {operation_id}

    original_claim = next(result for result in results if result)
    with Session(engine, expire_on_commit=False) as db:
        db.get(Tenant, tenant_id).status = "suspended"
        db.commit()
        assert claim_next_operation(db, at=_AT + timedelta(seconds=121)) is None
        assert db.get(MediaArchiveOperation, operation_id).lease_token == original_claim.lease_token
        db.get(Tenant, tenant_id).status = "active"
        db.commit()
        resumed = claim_next_operation(db, at=_AT + timedelta(seconds=122))
        assert resumed and resumed.operation_id == operation_id
        assert resumed.lease_token != original_claim.lease_token
