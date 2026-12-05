from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.auth import (
    Client,
    ClientPhone,
    DerivedGallery,
    NotificationDelivery,
    NotificationEvent,
    NotificationSetting,
    ParentGallery,
    PhotoAsset,
    PhotoFolder,
    PhotoSelection,
    SessionLocal,
    Tenant,
    now,
)
from app.main import app
from app.notification_delivery import process_next_notification
from app.notification_settings import setting_for
from app.open_selection_reminder import EVENT, render_reminder
from tests.tenant_fixtures import FIXTURE_TENANT_ID
from tests.test_notification_settings import authenticated, isolated_schema  # noqa: F401


@pytest.fixture
def selection(monkeypatch):
    from app import open_selection_reminder as reminder
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://fixture.pickyourpic.com.br")
    monkeypatch.setattr(reminder, "notification_channel_ready", lambda *a, **k: True)
    browser = authenticated()
    with SessionLocal() as db:
        tenant=db.get(Tenant,FIXTURE_TENANT_ID)
        tenant.canonical_host="fixture.pickyourpic.com.br"
        tenant.canonical_host_status="ready"
        client=Client(tenant_id=tenant.id, full_name="Cliente A", phone_e164="+5511999999876")
        parent=ParentGallery(tenant_id=tenant.id, name="Evento")
        db.add_all([client,parent]);db.flush()
        gallery=DerivedGallery(tenant_id=tenant.id, parent_gallery_id=parent.id, client_id=client.id, name="Galeria")
        db.add(gallery);db.flush()
        folder=PhotoFolder(tenant_id=tenant.id, parent_gallery_id=parent.id, derived_gallery_id=gallery.id,
                           name="Pasta", status="released", purpose="content")
        db.add(folder);db.flush()
        photo=PhotoAsset(tenant_id=tenant.id, parent_gallery_id=parent.id, derived_gallery_id=gallery.id,
                         folder_id=folder.id, filename="synthetic.jpg", storage_key="synthetic/photo.jpg")
        db.add(photo);db.flush()
        chosen=PhotoSelection(tenant_id=tenant.id, derived_gallery_id=gallery.id,client_id=client.id,photo_asset_id=photo.id)
        db.add_all([chosen,ClientPhone(tenant_id=tenant.id,client_id=client.id,phone_e164=client.phone_e164,verified_at=now())])
        setting=setting_for(db,EVENT,tenant_id=tenant.id)
        assert setting.push_enabled is False and setting.whatsapp_enabled is False
        setting.whatsapp_enabled=True
        db.commit()
        path=f"/admin/clients/{client.id}/selections/{gallery.id}/reminder"
        return browser,path,chosen.id,client.id,gallery.id


def prepare(selection):
    browser,path,*_=selection
    r=browser.get(path)
    assert r.status_code==200,r.text
    assert r.headers["Cache-Control"] == "private, no-store"
    return r.json()


def confirm(selection, preview):
    return selection[0].post(selection[1],json={k:preview[k] for k in ("intent_id","fingerprint")})


def test_preview_is_private_and_confirmation_queues_only_recipient_once(selection):
    preview=prepare(selection)
    assert preview["selected_count"]==1
    assert preview["url_carrinho"]=="https://fixture.pickyourpic.com.br/library/cart"
    assert preview["channels"][0]["available"] is True
    with SessionLocal() as db: assert db.scalar(select(func.count(NotificationEvent.id)))==0
    first=confirm(selection,preview)
    assert first.status_code==200,first.text
    assert first.headers["Cache-Control"] == "private, no-store"
    assert first.json()["deliveries"]==[{"channel":"whatsapp","status":"queued"}]
    assert confirm(selection,preview).json()==first.json()
    with SessionLocal() as db:
        events=list(db.scalars(select(NotificationEvent)))
        assert len(events)==1 and events[0].target_path=="/library/cart"
        assert "1 foto(s)" in events[0].whatsapp_body
        rows=list(db.scalars(select(NotificationDelivery)))
        assert len(rows)==1 and rows[0].recipient_id==selection[3]
    assert selection[0].get(selection[1],params={"event_id":first.json()["event_id"]}).json()==first.json()


@pytest.mark.parametrize("change",["selection","configuration","host","access"])
def test_changed_confirmation_never_creates_event(selection,change):
    preview=prepare(selection)
    with SessionLocal() as db:
        if change=="selection":db.delete(db.get(PhotoSelection,selection[2]))
        if change=="configuration":db.get(NotificationSetting,(FIXTURE_TENANT_ID,EVENT)).version+=1
        if change=="host":db.get(Tenant,FIXTURE_TENANT_ID).canonical_host="changed.pickyourpic.com.br"
        if change=="access":db.get(DerivedGallery,selection[4]).access_enabled=False
        db.commit()
    assert confirm(selection,preview).status_code==409
    with SessionLocal() as db:assert db.scalar(select(func.count(NotificationEvent.id)))==0


def test_worker_cancels_after_selection_removed_without_transport(selection):
    response=confirm(selection,prepare(selection));assert response.status_code==200,response.text
    with SessionLocal() as db:db.delete(db.get(PhotoSelection,selection[2]));db.commit()
    provider=Mock()
    assert process_next_notification("whatsapp",whatsapp_provider=provider)
    provider.send_transactional.assert_not_called()
    with SessionLocal() as db:assert db.scalar(select(NotificationDelivery)).status=="cancelled"


def test_other_tenant_and_other_client_cannot_read_or_request(selection):
    browser,path,_,client,gallery=selection
    preview=prepare(selection)
    with SessionLocal() as db:
        other=Tenant(photographer_name="Outro Tenant");db.add(other);db.flush()
        person=Client(tenant_id=other.id,full_name="Outra cliente",phone_e164="+5511999999875")
        db.add(person);db.commit();other_id=person.id
    assert browser.get(path.replace(str(client),str(other_id))).status_code==404
    assert browser.get(path.replace(str(gallery),str(uuid4()))).status_code in {404,409}
    from fastapi.testclient import TestClient
    assert TestClient(app).get(path).status_code==403
    assert browser.post(path,json={k:preview[k] for k in ("intent_id","fingerprint")},headers={"Origin":"https://attacker.invalid"}).status_code==403


def test_no_channel_is_not_a_success(selection):
    from app.auth import NotificationSetting
    with SessionLocal() as db:db.get(NotificationSetting,(FIXTURE_TENANT_ID,EVENT)).whatsapp_enabled=False;db.commit()
    preview=prepare(selection)
    assert preview["channels"]==[]
    assert confirm(selection,preview).status_code==409


@pytest.mark.parametrize("url",["https://evil.invalid/library/cart?token=x","http://fixture.pickyourpic.com.br/library/cart","https://fixture.pickyourpic.com.br@evil.invalid/library/cart","https://fixture.pickyourpic.com.br/library/cart#client"])
def test_url_renderer_rejects_noncanonical_shape(url):
    with pytest.raises(ValueError):render_reminder("{{numero_fotos}} {{url_carrinho}}",{"numero_fotos":"1","url_carrinho":url},140)


def test_push_without_whatsapp_targets_only_valid_client_subscriptions(selection):
    from datetime import timedelta

    from app.auth import AuthSession, PushSubscription, token_hash
    with SessionLocal() as db:
        setting=db.get(NotificationSetting,(FIXTURE_TENANT_ID,EVENT))
        setting.whatsapp_enabled=False;setting.push_enabled=True
        session=AuthSession(tenant_id=FIXTURE_TENANT_ID,role="client",subject_id=selection[3],
            client_subject_id=selection[3],token_hash=token_hash("reminder-client-only"),expires_at=now()+timedelta(hours=1))
        db.add(session);db.flush()
        db.add(PushSubscription(tenant_id=FIXTURE_TENANT_ID,role="client",subject_id=selection[3],
            client_subject_id=selection[3],session_id=session.id,endpoint_fingerprint="b"*64,encrypted_subscription="synthetic"))
        db.commit()
    snap=prepare(selection)
    assert snap["channels"][0]["channel"]=="push" and snap["channels"][0]["available"] is True
    response=confirm(selection,snap);assert response.status_code==200,response.text
    assert response.json()["deliveries"]==[{"channel":"push","status":"queued"}]
    with SessionLocal() as db:
        event=db.scalar(select(NotificationEvent))
        assert event.target_path=="/library/cart" and "https://fixture.pickyourpic.com.br/library/cart" in event.push_body
        assert db.scalar(select(NotificationDelivery)).recipient_id==selection[3]


def test_disabled_whatsapp_gate_does_not_claim_delivery(selection,monkeypatch):
    monkeypatch.setenv("TRANSACTIONAL_WHATSAPP_ENABLED","false")
    snap=prepare(selection)
    assert snap["channels"][0]["available"] is False
    assert confirm(selection,snap).status_code==409


def test_repeated_receipt_survives_completion_but_other_context_cannot_read(selection):
    snap=prepare(selection);first=confirm(selection,snap);assert first.status_code==200,first.text
    with SessionLocal() as db:db.delete(db.get(PhotoSelection,selection[2]));db.commit()
    assert confirm(selection,snap).json()==first.json()
    path=selection[1].replace(str(selection[3]),str(uuid4()))
    assert selection[0].get(path,params={"event_id":first.json()["event_id"]}).status_code==404


def test_canonical_gallery_reminder_preserves_current_saas_access(selection):
    from app.auth import GalleryClientState, ParentGalleryRegistration
    from app.notification_delivery import recipient_allowed
    browser,_,chosen_id,client_id,legacy_gallery_id=selection
    with SessionLocal() as db:
        legacy=db.get(DerivedGallery,legacy_gallery_id)
        parent_id=legacy.parent_gallery_id
        chosen=db.get(PhotoSelection,chosen_id)
        photo=db.get(PhotoAsset,chosen.photo_asset_id)
        folder=db.get(PhotoFolder,photo.folder_id)
        photo.derived_gallery_id=None;folder.derived_gallery_id=None
        chosen.derived_gallery_id=None;chosen.parent_gallery_id=parent_id
        db.add_all([GalleryClientState(tenant_id=FIXTURE_TENANT_ID,parent_gallery_id=parent_id,client_id=client_id,status="active"),
            ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,parent_gallery_id=parent_id,client_id=client_id,status="active")])
        db.commit()
    canonical=(browser,f"/admin/clients/{client_id}/selections/{parent_id}/reminder",chosen_id,client_id,parent_id)
    snap=prepare(canonical);assert snap["selected_count"]==1
    response=confirm(canonical,snap);assert response.status_code==200,response.text
    with SessionLocal() as db:
        event=db.scalar(select(NotificationEvent));delivery=db.scalar(select(NotificationDelivery))
        assert event.derived_gallery_id is None and event.parent_gallery_id==parent_id
        assert recipient_allowed(db,event,delivery) is True
        db.get(ParentGallery,parent_id).active=False;db.commit()
        assert recipient_allowed(db,event,delivery) is False


def test_worker_accepts_only_the_current_clients_verified_whatsapp(selection,monkeypatch):
    from app import notification_delivery as delivery
    from app.messaging import WhatsAppDeliveryResult
    response=confirm(selection,prepare(selection));assert response.status_code==200,response.text
    provider=Mock()
    provider.send_transactional.return_value=WhatsAppDeliveryResult("synthetic-receipt","+5511999999876","accepted")
    def own_provider(db,*,tenant_id,adapter):
        assert tenant_id==FIXTURE_TENANT_ID
        return provider
    monkeypatch.setattr(delivery,"provider_for",own_provider)
    monkeypatch.setattr(delivery,"require_ready_channel",lambda *args,**kwargs: None)
    assert process_next_notification("whatsapp",whatsapp_provider=provider) is True
    args,kwargs=provider.send_transactional.call_args
    assert args[0]=="+5511999999876" and "1 foto(s)" in args[1]
    assert "https://fixture.pickyourpic.com.br/library/cart" in args[1]
    assert kwargs["idempotency_key"].startswith("notification:")
    with SessionLocal() as db:assert db.scalar(select(NotificationDelivery)).status=="accepted"
    assert process_next_notification("whatsapp",whatsapp_provider=provider) is False
    provider.send_transactional.assert_called_once()
