"""Preferências de produto, sem alterar execução ou estado das buscas faciais."""

from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Tenant
from app.facial.closure_gate import lock_facial_tenant


class FacialPhotoOptionsInput(BaseModel):
    model_config = {"extra": "forbid"}
    facial_library_enabled: StrictBool
    facial_camera_enabled: StrictBool


def photo_options(tenant: Tenant) -> dict[str, bool]:
    return {"facial_library_enabled": tenant.facial_library_enabled,
            "facial_camera_enabled": tenant.facial_camera_enabled}


def read_photo_options(db: Session, tenant_id: UUID, *, lock: bool = False) -> Tenant:
    tenant = lock_facial_tenant(db, tenant_id) if lock else db.scalar(
        select(Tenant).where(Tenant.id == tenant_id).execution_options(populate_existing=True)
    )
    if tenant is None or tenant.status != "active" or tenant.lifecycle == "closed":
        raise HTTPException(403, "Acesso negado.")
    return tenant


def require_photo_source(db: Session, tenant_id: UUID, source: str | None, *, lock: bool = False) -> None:
    tenant = read_photo_options(db, tenant_id, lock=lock)
    if source is None:
        if tenant.facial_library_enabled and tenant.facial_camera_enabled:
            return  # Compatibilidade com clientes anteriores enquanto não há restrição.
        raise HTTPException(409, "As opções de foto mudaram. Atualize a página para continuar.",
                            headers={"X-Facial-Error-Code": "photo_source_required"})
    if source not in {"library", "camera"}:
        raise HTTPException(422, "Opção de foto inválida.",
                            headers={"X-Facial-Error-Code": "photo_source_invalid"})
    enabled = tenant.facial_library_enabled if source == "library" else tenant.facial_camera_enabled
    if not enabled:
        raise HTTPException(409, "Esta opção de foto foi desabilitada pelo fotógrafo.",
                            headers={"X-Facial-Error-Code": "photo_source_disabled"})
