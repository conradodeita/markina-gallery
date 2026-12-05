"""Corridas em PostgreSQL sintético, com o mesmo lock usado no checkout."""
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.auth import AdminUser, Client, NotificationDelivery, NotificationEvent, PhotoSelection
from app.open_selection_reminder import confirm, preview
from tests import test_notification_settings as configuration_fixture
from tests import test_open_selection_reminder as selection_fixture
from tests.tenant_fixtures import FIXTURE_TENANT_ID
from tests.test_tenant_client_isolation import client_db  # noqa: F401


def test_duplicate_intent_and_finalization_serialize_on_client(client_db, monkeypatch):  # noqa: F811
    if client_db.bind.dialect.name != "postgresql":
        pytest.skip("Concorrência exige PostgreSQL descartável.")
    monkeypatch.setenv("TRANSACTIONAL_WHATSAPP_ENABLED", "true")
    factory = sessionmaker(bind=client_db.bind)
    monkeypatch.setattr(configuration_fixture, "SessionLocal", factory)
    monkeypatch.setattr(selection_fixture, "SessionLocal", factory)
    _, _, selection_id, client_id, gallery_id = selection_fixture.selection.__wrapped__(monkeypatch)
    with factory() as db:
        admin_id = db.scalar(select(AdminUser.id))
        snapshot, _, _ = preview(db, tenant_id=FIXTURE_TENANT_ID, client_id=client_id, gallery_id=gallery_id)
        assert snapshot["channels"] and snapshot["channels"][0]["available"] is True
        db.commit()

    def send(snapshot):
        with factory() as db:
            result = confirm(db, tenant_id=FIXTURE_TENANT_ID, admin_id=admin_id, client_id=client_id,
                gallery_id=gallery_id, intent_id=UUID(snapshot["intent_id"]), fingerprint=snapshot["fingerprint"])
            db.commit()
            return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, [snapshot, snapshot]))
    assert results[0] == results[1]
    with factory() as db:
        assert db.scalar(select(func.count(NotificationEvent.id))) == 1
        assert db.scalar(select(func.count(NotificationDelivery.id))) == 1
        another, _, _ = preview(db, tenant_id=FIXTURE_TENANT_ID, client_id=client_id, gallery_id=gallery_id)
        db.commit()
    with factory() as finalizer, ThreadPoolExecutor(max_workers=1) as pool:
        finalizer.scalar(select(Client.id).where(Client.id == client_id).with_for_update())
        finalizer.delete(finalizer.get(PhotoSelection, selection_id))
        finalizer.flush()
        pending = pool.submit(send, another)
        finalizer.commit()
        with pytest.raises(HTTPException) as error:
            pending.result(timeout=20)
        assert error.value.status_code == 409
    with factory() as db:
        assert db.scalar(select(func.count(NotificationEvent.id))) == 1
        assert db.scalar(select(func.count(NotificationDelivery.id))) == 1
