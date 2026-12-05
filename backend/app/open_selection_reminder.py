"""Lembrete manual; snapshots, autorização e filas, sem transporte HTTP."""
import json
import re
from datetime import UTC
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.acervo_context import owned_record
from app.auth import (
    AuthSession,
    Client,
    ClientPhone,
    DerivedGallery,
    GalleryClientState,
    NotificationDelivery,
    NotificationEvent,
    NotificationSetting,
    ParentGallery,
    PhotoFolder,
    PushSubscription,
    Tenant,
    audit,
    now,
)
from app.checkout import client_photo_is_frozen_any, selected_photos
from app.folder_access import folder_media_is_local, folder_selection_checkout_allowed
from app.notification_contract import whatsapp_event_gate_open
from app.notification_settings import enqueue_event, setting_for, validate_text
from app.private_membership import client_has_operational_membership
from app.public_gallery_access import PublicGalleryAccessDenied, require_public_gallery_browsing
from app.tenant_hosts import CanonicalHostError, canonical_host_for_tenant, normalize_canonical_host
from app.whatsapp_channel import notification_channel_ready

EVENT = "open_selection_reminder"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:32]


def cart_url(db, tenant_id):
    tenant = db.get(Tenant, tenant_id, populate_existing=True)
    host = canonical_host_for_tenant(db, tenant) if tenant else None
    if not host:
        raise CanonicalHostError("Endereço da conta indisponível.")
    return f"https://{host}/library/cart"


def render_reminder(body, values, limit):
    body = validate_text(EVENT, body, limit, channel="whatsapp" if limit > 140 else "push")
    url = str(values.get("url_carrinho", ""))
    if url:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname
                or normalize_canonical_host(parsed.hostname) != parsed.hostname
                or parsed.netloc != parsed.hostname or parsed.path != "/library/cart"
                or parsed.query or parsed.fragment or re.search(r"[\s\\\x00-\x1f]", url)):
            raise ValueError("Link de carrinho inválido.")
    quantity = str(values.get("numero_fotos", ""))
    if quantity and not re.fullmatch(r"[1-9][0-9]*", quantity):
        raise ValueError("Quantidade inválida.")
    result = body.replace("{{numero_fotos}}", quantity).replace("{{url_carrinho}}", url)
    if len(result) > limit:
        raise ValueError("A mensagem preenchida excede o limite. Encurte o texto em Notificações.")
    return result


def selection_context(db, tenant_id, client_id, gallery_id):
    client = owned_record(db, Client, client_id, tenant_id=tenant_id)
    if not client:
        raise HTTPException(404, "Cliente não encontrado.")
    gallery = owned_record(db, DerivedGallery, gallery_id, tenant_id=tenant_id)
    if gallery:
        parent = owned_record(db, ParentGallery, gallery.parent_gallery_id, tenant_id=tenant_id)
        allowed = gallery.access_enabled and client_has_operational_membership(db, gallery=gallery, client_id=client.id)
    else:
        parent = owned_record(db, ParentGallery, gallery_id, tenant_id=tenant_id)
        gallery = db.scalar(select(GalleryClientState).where(
            GalleryClientState.tenant_id == tenant_id, GalleryClientState.parent_gallery_id == gallery_id,
            GalleryClientState.client_id == client_id, GalleryClientState.status == "active"))
        allowed = bool(gallery)
        try:
            require_public_gallery_browsing(db, parent_gallery_id=gallery_id, client_id=client_id)
        except PublicGalleryAccessDenied:
            allowed = False
    if not parent or not parent.active or parent.lifecycle_status != "active" or not allowed:
        raise HTTPException(409, "A seleção não está disponível para lembrete.")
    selections, photos = selected_photos(db, gallery=gallery, client=client, include_expired=True)
    if (not selections or len(selections) != len(photos)
            or any(client_photo_is_frozen_any(db, client_id=client_id, photo_id=p.id) for p in photos)):
        raise HTTPException(409, "A seleção mudou, foi finalizada ou não está mais disponível.")
    photos_by_id = {photo.id: photo for photo in photos}
    for selection in selections:
        folder = owned_record(db, PhotoFolder, photos_by_id[selection.photo_asset_id].folder_id, tenant_id=tenant_id)
        if not folder or not folder_media_is_local(db, folder) or not folder_selection_checkout_allowed(
                db, folder, client_id=client_id, selected_at=selection.created_at):
            raise HTTPException(409, "As fotos selecionadas não estão disponíveis para finalizar.")
    url = cart_url(db, tenant_id)
    revision = digest({"url": url, "selections": sorted(
        (str(s.id), str(s.photo_asset_id), s.created_at.isoformat()) for s in selections)})
    return client, parent, gallery, len(photos), url, revision


def preview(db, *, tenant_id, client_id, gallery_id):
    import os

    from app.push_subscriptions import push_enabled

    client, parent, gallery, quantity, url, revision = selection_context(db, tenant_id, client_id, gallery_id)
    setting = setting_for(db, EVENT, tenant_id=tenant_id)
    values = {"numero_fotos": str(quantity), "url_carrinho": url}
    push_available = push_enabled() and bool(db.scalar(select(PushSubscription.id).join(
        AuthSession, AuthSession.id == PushSubscription.session_id).where(
        PushSubscription.tenant_id == tenant_id, PushSubscription.subject_id == client_id,
        PushSubscription.role == "client", PushSubscription.active.is_(True),
        AuthSession.tenant_id == tenant_id, AuthSession.subject_id == client_id,
        AuthSession.role == "client", AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now()).limit(1)))
    whatsapp_available = (whatsapp_event_gate_open(EVENT, global_gate_enabled=
        os.getenv("TRANSACTIONAL_WHATSAPP_ENABLED", "false").lower() == "true")
        and notification_channel_ready(db, tenant_id=tenant_id)
        and bool(db.scalar(select(ClientPhone.id).where(ClientPhone.tenant_id == tenant_id,
            ClientPhone.client_id == client_id, ClientPhone.active.is_(True),
            ClientPhone.verified_at.is_not(None)).limit(1))))
    channels = []
    for channel, available in (("push", push_available), ("whatsapp", whatsapp_available)):
        if getattr(setting, channel + "_enabled"):
            channels.append({"channel": channel, "available": available,
                "title": render_reminder(setting.push_title, values, 60) if channel == "push" else "",
                "body": render_reminder(getattr(setting, channel + "_body"), values, 140 if channel == "push" else 500)})
    result = {"client": client.full_name, "selected_count": quantity, "url_carrinho": url,
              "selection_revision": revision, "channels": channels, "template_version": setting.version}
    result["fingerprint"] = digest(result)
    result["intent_id"] = str(uuid4())
    return result, parent, gallery


def receipt(db, event):
    rows = list(db.scalars(select(NotificationDelivery).where(
        NotificationDelivery.tenant_id == event.tenant_id, NotificationDelivery.event_id == event.id)
        .order_by(NotificationDelivery.channel, NotificationDelivery.id)))
    created = event.created_at
    created = created.replace(tzinfo=UTC) if created.tzinfo is None else created.astimezone(UTC)
    return {"event_id": str(event.id), "created_at": created.isoformat(),
            "deliveries": [{"channel": row.channel, "status": row.status} for row in rows]}


def confirm(db, *, tenant_id, admin_id, client_id, gallery_id, intent_id, fingerprint):
    # Same first lock as selection and checkout; duplicate intents cannot race.
    client = db.scalar(select(Client).where(Client.tenant_id == tenant_id, Client.id == client_id).with_for_update())
    if not client:
        raise HTTPException(404, "Cliente não encontrado.")
    prefix = f"selection-reminder:{tenant_id.hex}:{client_id.hex}:{gallery_id.hex}:{intent_id.hex}:"
    existing = db.scalar(select(NotificationEvent).where(NotificationEvent.tenant_id == tenant_id,
        NotificationEvent.event_type == EVENT, NotificationEvent.event_key.startswith(prefix)))
    if existing:
        return receipt(db, existing)
    setting_for(db, EVENT, tenant_id=tenant_id)
    db.scalar(select(NotificationSetting).where(NotificationSetting.tenant_id == tenant_id,
        NotificationSetting.event_type == EVENT).with_for_update().execution_options(populate_existing=True))
    snapshot, parent, gallery = preview(db, tenant_id=tenant_id, client_id=client_id, gallery_id=gallery_id)
    if snapshot["fingerprint"] != fingerprint:
        raise HTTPException(409, "A seleção ou configuração mudou. Confira o lembrete novamente.")
    channels = frozenset(c["channel"] for c in snapshot["channels"] if c["available"])
    if not channels:
        raise HTTPException(409, "Nenhum canal disponível. Configure Notificações e os canais do cliente.")
    event = enqueue_event(db, event_type=EVENT, event_key=prefix + snapshot["selection_revision"],
        values={"numero_fotos": str(snapshot["selected_count"]), "url_carrinho": snapshot["url_carrinho"]},
        target_path="/library/cart", recipients=[client_id], tenant_id=tenant_id,
        parent_gallery_id=parent.id, derived_gallery_id=gallery.id if isinstance(gallery, DerivedGallery) else None,
        client_id=client_id, channels=channels)
    audit(db, "notification.open_selection_reminder_requested", f"{admin_id}:{event.id}", tenant_id=tenant_id)
    db.flush()
    return receipt(db, event)


def delivery_allowed(db, event):
    try:
        parts = event.event_key.split(":")
        if (len(parts) != 6 or parts[0] != "selection-reminder" or UUID(parts[1]) != event.tenant_id
                or UUID(parts[2]) != event.client_id):
            return False
        context = selection_context(db, event.tenant_id, event.client_id, UUID(parts[3]))
        return context[-1] == parts[-1]
    except (HTTPException, CanonicalHostError, ValueError):
        return False


def read_receipt(db, *, tenant_id, client_id, gallery_id, event_id):
    event = owned_record(db, NotificationEvent, event_id, tenant_id=tenant_id)
    prefix = f"selection-reminder:{tenant_id.hex}:{client_id.hex}:{gallery_id.hex}:"
    if not event or event.event_type != EVENT or not event.event_key.startswith(prefix):
        raise HTTPException(404, "Solicitação não encontrada.")
    return receipt(db, event)
