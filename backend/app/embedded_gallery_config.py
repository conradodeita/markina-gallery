"""Configuração por galeria e resolução do contexto do modal incorporado."""

from os import getenv
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.acervo_context import require_active_owner
from app.auth import GalleryAccessCapability, ParentGallery, Tenant, audit, now
from app.gallery_access import reconstruct_gallery_capability_token
from app.public_origin import PublicOriginError, public_app_origin
from app.tenant_hosts import (
    CanonicalHostError,
    canonical_host_for_tenant,
    normalize_canonical_host,
    request_hostname,
)


class EmbeddedGalleryConfigInput(BaseModel):
    origin: str | None = Field(max_length=270)


class EmbeddedGalleryConfig(BaseModel):
    origin: str | None
    embed_url: str | None
    direct_url: str | None
    republish_required: bool


def _normalize_origin(value: str) -> str:
    value = value.strip()
    try:
        if any(char.isspace() or char in "\\*%?#@" for char in value):
            raise ValueError()
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.path not in {"", "/"}:
            raise ValueError()
        host = normalize_canonical_host(parsed.hostname or "")
        port = parsed.port
        if port == 0 or parsed.netloc.endswith(":"):
            raise ValueError()
    except ValueError as error:
        raise HTTPException(422, "Informe uma origem HTTPS exata, sem caminho ou curinga.") from error
    return f"https://{host}" if port in {None, 443} else f"https://{host}:{port}"


def _tenant_origin(db: Session, request: Request, tenant_id: UUID) -> str:
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        raise CanonicalHostError("Origem da galeria indisponível.")
    hostname = canonical_host_for_tenant(db, tenant)
    if hostname:
        return f"https://{hostname}"
    environment = getenv("APP_ENV", "development").lower()
    if environment in {"development", "test", "local"}:
        return public_app_origin(environment, local_fallback=str(request.base_url))
    raise CanonicalHostError("Origem da galeria indisponível.")


def _eligible_parent(parent: ParentGallery) -> bool:
    return parent.active and parent.lifecycle_status == "active" and parent.access_mode == "standard"


def _public_capability(
    db: Session, parent: ParentGallery, *, capability_id: UUID | None = None, lock: bool = False,
) -> GalleryAccessCapability | None:
    query = select(GalleryAccessCapability).where(
        GalleryAccessCapability.tenant_id == parent.tenant_id,
        GalleryAccessCapability.parent_gallery_id == parent.id,
        GalleryAccessCapability.scope == "public_gallery",
        GalleryAccessCapability.status == "active",
        GalleryAccessCapability.token_mode == "signed_v1",
        GalleryAccessCapability.client_id.is_(None),
        GalleryAccessCapability.derived_gallery_id.is_(None),
        or_(GalleryAccessCapability.expires_at.is_(None), GalleryAccessCapability.expires_at > now()),
    )
    if capability_id is not None:
        query = query.where(GalleryAccessCapability.id == capability_id)
    if lock:
        query = query.with_for_update()
    return db.scalar(query.execution_options(populate_existing=True))


def invalidate_embedded_auth(parent: ParentGallery) -> None:
    """Invalida trechos e tentativas anteriores ao mudar elegibilidade da galeria."""
    if parent.embedded_auth_origin:
        parent.embedded_auth_revision = uuid4()


def resolve_embedded_gallery(
    db: Session, request: Request, embed_id: str, *, lock: bool = False,
) -> tuple[ParentGallery, GalleryAccessCapability] | None:
    try:
        raw_revision, raw_capability = embed_id.split(".", 1)
        revision = UUID(raw_revision)
        capability_id = UUID(raw_capability)
    except ValueError:
        return None
    query = select(ParentGallery).where(
        ParentGallery.embedded_auth_revision == revision,
        ParentGallery.embedded_auth_origin.is_not(None),
    )
    if lock:
        query = query.with_for_update()
    parent = db.scalar(query.execution_options(populate_existing=True))
    if not parent or not _eligible_parent(parent):
        return None
    try:
        origin = _tenant_origin(db, request, parent.tenant_id)
        expected_host = urlsplit(origin).netloc
        host = request.headers.get("host", "")
        # A entrada local pode usar porta explícita. Em hosts públicos, :443 é equivalente.
        if expected_host != host.lower() and origin != f"https://{request_hostname(host)}":
            return None
    except (CanonicalHostError, PublicOriginError):
        return None
    capability = _public_capability(db, parent, capability_id=capability_id, lock=lock)
    if not capability:
        return None
    require_active_owner(db, parent.tenant_id)
    return parent, capability


def embedded_gallery_direct_url(
    db: Session, request: Request, parent: ParentGallery, capability: GalleryAccessCapability,
) -> str:
    origin = _tenant_origin(db, request, parent.tenant_id)
    return f"{origin}/?access_token={reconstruct_gallery_capability_token(capability)}"


def _config_response(
    db: Session, request: Request, parent: ParentGallery, capability: GalleryAccessCapability | None,
) -> EmbeddedGalleryConfig:
    embed_url = direct_url = None
    if parent.embedded_auth_origin and parent.embedded_auth_revision and capability:
        try:
            origin = _tenant_origin(db, request, parent.tenant_id)
            embed_url = f"{origin}/embed/gallery/{parent.embedded_auth_revision}.{capability.id}"
            direct_url = embedded_gallery_direct_url(db, request, parent, capability)
        except (CanonicalHostError, PublicOriginError) as error:
            raise HTTPException(503, "Origem pública indisponível.") from error
    return EmbeddedGalleryConfig(
        origin=parent.embedded_auth_origin,
        embed_url=embed_url,
        direct_url=direct_url,
        republish_required=bool(
            capability and parent.embedded_auth_initial_capability_id
            and parent.embedded_auth_initial_capability_id != capability.id
        ),
    )


def embedded_gallery_config_router(db_session, directory_tenant_id, require_same_origin) -> APIRouter:
    router = APIRouter()
    DatabaseSession = Annotated[Session, Depends(db_session)]
    config_route = "/admin/parent-galleries/{gallery_id}/embedded-auth"

    def owned_gallery(db: Session, request: Request, gallery_id: UUID, *, lock: bool) -> ParentGallery:
        tenant_id = directory_tenant_id(db, request)
        require_active_owner(db, tenant_id)
        query = select(ParentGallery).where(
            ParentGallery.id == gallery_id,
            ParentGallery.tenant_id == tenant_id,
            ParentGallery.lifecycle_status != "deleted",
        )
        if lock:
            query = query.with_for_update()
        parent = db.scalar(query.execution_options(populate_existing=True))
        if not parent:
            raise HTTPException(404, "Galeria não encontrada.")
        return parent

    @router.get(config_route)
    def get_config(gallery_id: UUID, request: Request, response: Response,
                   db: DatabaseSession) -> EmbeddedGalleryConfig:
        response.headers["Cache-Control"] = "no-store"
        parent = owned_gallery(db, request, gallery_id, lock=False)
        capability = _public_capability(db, parent) if _eligible_parent(parent) else None
        return _config_response(db, request, parent, capability)

    @router.put(config_route)
    def put_config(gallery_id: UUID, payload: EmbeddedGalleryConfigInput, request: Request,
                   response: Response, db: DatabaseSession) -> EmbeddedGalleryConfig:
        response.headers["Cache-Control"] = "no-store"
        require_same_origin(request)
        parent = owned_gallery(db, request, gallery_id, lock=True)
        origin = _normalize_origin(payload.origin) if payload.origin is not None else None
        capability = None
        if origin:
            capability = _public_capability(db, parent, lock=True) if _eligible_parent(parent) else None
            if not capability:
                raise HTTPException(409, "A incorporação requer uma galeria Padrão com link público ativo. "
                                    "Se o link for antigo, substitua-o antes de habilitar.")
        if parent.embedded_auth_origin == origin:
            return _config_response(db, request, parent, capability)
        parent.embedded_auth_origin = origin
        if capability:
            invalidate_embedded_auth(parent)
            parent.embedded_auth_initial_capability_id = parent.embedded_auth_initial_capability_id or capability.id
        else:
            parent.embedded_auth_revision = None
            parent.embedded_auth_initial_capability_id = None
        result = _config_response(db, request, parent, capability)
        audit(db, "parent_gallery.embedded_auth.updated", str(parent.id), tenant_id=parent.tenant_id)
        db.commit()
        return result

    @router.get("/embed/gallery/{embed_id}/metadata")
    def metadata(embed_id: str, request: Request, response: Response,
                 db: DatabaseSession) -> dict[str, str]:
        context = resolve_embedded_gallery(db, request, embed_id)
        if not context:
            raise HTTPException(404, "Incorporação indisponível.", headers={"Cache-Control": "no-store"})
        parent, capability = context
        response.headers["Cache-Control"] = "no-store"
        return {
            "origin": parent.embedded_auth_origin,
            "direct_url": embedded_gallery_direct_url(db, request, parent, capability),
        }

    return router
