"""Marca comercial pelo contexto autorizado; entrada genérica usa apenas o produto."""

from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.acervo_context import client_tenant_id, owned_record, require_active_owner
from app.auth import BrandingSettings, DerivedGallery, ParentGallery, Role, Tenant, current_session
from app.gallery_access import resolve_gallery_capability
from app.tenant_hosts import tenant_for_host


def branding_tenant_id(db: Session, request: Request, access_token: str | None) -> UUID | None:
    if access_token is not None:
        capability = resolve_gallery_capability(db, access_token)
        if capability is None:
            return None
        try:
            parent = owned_record(db, ParentGallery, capability.parent_gallery_id,
                                  tenant_id=capability.tenant_id)
            if not parent or not parent.active or parent.lifecycle_status != "active":
                return None
            if capability.derived_gallery_id:
                gallery = owned_record(db, DerivedGallery, capability.derived_gallery_id,
                                       tenant_id=capability.tenant_id)
                if not gallery or not gallery.access_enabled:
                    return None
        except HTTPException:
            return None
        return capability.tenant_id
    try:
        session = current_session(request)
        if session.role == Role.CLIENT:
            return client_tenant_id(db, session.subject_id)
        require_active_owner(db, session.tenant_id)
        return session.tenant_id
    except HTTPException:
        return None


def branding_settings(db: Session, *, tenant_id: UUID, create: bool = False) -> BrandingSettings | None:
    require_active_owner(db, tenant_id)
    if create:
        db.scalar(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update())
        require_active_owner(db, tenant_id)
    settings = db.scalar(select(BrandingSettings).where(
        BrandingSettings.tenant_id == tenant_id,
    ).execution_options(populate_existing=True))
    if settings is None and create:
        settings = BrandingSettings(tenant_id=tenant_id)
        db.add(settings)
        db.flush()
    return settings


def login_photo_settings_for_host(
    db: Session, request: Request, access_token: str | None,
) -> BrandingSettings | None:
    """Resolve only the public login art when no session or invitation selected a brand."""
    if access_token is not None:
        return None
    tenant = tenant_for_host(db, request.headers.get("host"))
    if tenant is None:
        return None
    try:
        return branding_settings(db, tenant_id=tenant.id)
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        return None


def technical_branding() -> dict:
    return {"login_title": "Sua galeria, do seu jeito.",
            "login_intro": "Entre para acessar fotos, seleções e entregas — ou gerenciar sua operação.",
            "login_helper": "Escolha seu tipo de acesso para continuar.",
            "appearance_palette": "neutral", "logo_url": None, "app_icon_url": None, "favicon_url": None,
            "login_photo_url": None}
