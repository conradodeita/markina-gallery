"""Contratos do hotfix: autorização antes de mídia e rollback que preserva falha SQL."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.auth import (
    Base,
    MediaDerivative,
    MediaJob,
    ParentGallery,
    PhotoAsset,
    PhotoFolder,
    SessionLocal,
    Tenant,
    TenantCreditWallet,
    engine,
)
from app.media import enqueue_derivatives, generate_derivatives
from tests.tenant_fixtures import FIXTURE_TENANT_ID


@pytest.fixture(autouse=True)
def isolated_database():
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        Base.metadata.drop_all(connection)
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
    Base.metadata.create_all(engine)


def prepare_photo(db, tmp_path, monkeypatch):
    source = tmp_path / "source"
    derivative = tmp_path / "derivatives"
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(source))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivative))
    parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Synthetic lock regression")
    db.add(parent)
    db.flush()
    folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Synthetic folder")
    db.add(folder)
    db.flush()
    photo = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
                       folder_id=folder.id, filename="fixture.jpg", storage_key="event/fixture.jpg", available=False)
    db.add(photo)
    db.commit()
    job = enqueue_derivatives(db, photo)
    job.status, job.attempts = "processing", 1
    db.commit()
    path = source / photo.storage_key
    path.parent.mkdir(parents=True)
    Image.new("RGB", (80, 60), (40, 70, 90)).save(path, format="JPEG")
    return photo, job, derivative


def test_database_flush_failure_preserves_original_error_and_marks_durable_job_failed(tmp_path, monkeypatch):
    def fail_insert(_mapper, _connection, _target):
        raise OperationalError("synthetic derivative flush", {}, RuntimeError("synthetic deadlock"))

    with SessionLocal() as db:
        photo, job, _ = prepare_photo(db, tmp_path, monkeypatch)
        job_id = job.id
        event.listen(MediaDerivative, "before_insert", fail_insert)
        try:
            with pytest.raises(OperationalError, match="synthetic deadlock"):
                generate_derivatives(db, photo, job)
        finally:
            event.remove(MediaDerivative, "before_insert", fail_insert)
        persisted = db.get(MediaJob, job_id)
        assert persisted.status == "failed"
        assert persisted.attempts == 1
        assert not db.get(PhotoAsset, photo.id).available
        assert not db.query(MediaDerivative).filter_by(photo_asset_id=photo.id).all()


def test_suspended_account_cannot_generate_or_publish_derivatives(tmp_path, monkeypatch):
    with SessionLocal() as db:
        photo, job, derivatives = prepare_photo(db, tmp_path, monkeypatch)
        tenant = db.get(Tenant, FIXTURE_TENANT_ID)
        tenant.status = "suspended"
        db.commit()
        with pytest.raises(HTTPException) as denied:
            generate_derivatives(db, photo, job)
        assert denied.value.status_code == 403
        assert not derivatives.exists()
        assert not db.get(PhotoAsset, photo.id).available


@pytest.mark.parametrize("entrypoint", ["onboarding", "reserve"])
def test_upload_admission_uses_no_key_update_without_bypassing_account_lifecycle(entrypoint):
    from app import photographer_credits, photographer_onboarding

    with SessionLocal() as db:
        if db.get(TenantCreditWallet, FIXTURE_TENANT_ID) is None:
            db.add(TenantCreditWallet(tenant_id=FIXTURE_TENANT_ID, mode="unmetered"))
            db.commit()
        locks = []

        def record(statement_context):
            compiled = str(statement_context.statement.compile(dialect=postgresql.dialect()))
            if "\nFROM tenant " in compiled and " FOR " in compiled:
                locks.append(compiled)

        event.listen(db, "do_orm_execute", record)
        def admit():
            if entrypoint == "onboarding":
                photographer_onboarding.require_upload_ready(
                    db, tenant_id=FIXTURE_TENANT_ID, admin_id=uuid4(),
                )
            else:
                return photographer_credits.reserve_photo_credit(
                    db, FIXTURE_TENANT_ID, uuid4(), "synthetic/upload.jpg", None,
                )

        admit()
        assert locks and all("FOR NO KEY UPDATE" in sql for sql in locks)
        tenant = db.get(Tenant, FIXTURE_TENANT_ID)
        tenant.lifecycle = "closing"
        db.commit()
        with pytest.raises(HTTPException) as denied:
            admit()
        assert denied.value.status_code == 409


@pytest.mark.parametrize("no_key_update, expected", [(False, "FOR UPDATE"), (True, "FOR NO KEY UPDATE")])
def test_payment_account_lock_keeps_default_and_uses_explicit_upload_mode(no_key_update, expected):
    from app.payment_availability import lock_payment_account

    with SessionLocal() as db:
        locks = []

        def record(statement_context):
            compiled = str(statement_context.statement.compile(dialect=postgresql.dialect()))
            if "\nFROM tenant " in compiled and " FOR " in compiled:
                locks.append(compiled)

        event.listen(db, "do_orm_execute", record)
        lock_payment_account(db, FIXTURE_TENANT_ID, no_key_update=no_key_update)
        assert len(locks) == 1 and expected in locks[0]
