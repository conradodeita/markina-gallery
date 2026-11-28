"""Conversão local, explícita e idempotente da carteira do tenant do proprietário.

Não é uma rota nem executa commit. O operador precisa comprovar quiescência dos
uploads do tenant antes de chamar o procedimento dentro de transação autorizada.
"""

import json
import re
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import (
    AdminUser,
    AuditEvent,
    MediaArchiveOperation,
    MediaArchiveRecoveryCreditReservation,
    MercadoPagoCreditPurchase,
    PhotoCreditOperation,
    PhotographerCreditEntry,
    PrivateUploadBatch,
    Tenant,
    TenantAdmin,
    TenantCreditWallet,
)
from app.system_monitor.models import PlatformOwner

_EVENT = "credit.owner_wallet_converted"


def convert_owner_wallet(
    db: Session, *, actor_admin_id: UUID, request_id: UUID,
    owner_writes_quiesced: bool, candidate_sha: str,
) -> UUID:
    """Converte somente a carteira própria; caller autorizado controla commit."""
    if not owner_writes_quiesced:
        raise HTTPException(409, "Novos uploads do proprietário precisam estar pausados.")
    if not re.fullmatch(r"[0-9a-f]{40}", candidate_sha):
        raise HTTPException(422, "SHA do candidato inválido.")

    owner = db.get(PlatformOwner, 1, with_for_update=True)
    actor = db.get(AdminUser, actor_admin_id)
    if owner is None or owner.admin_user_id != actor_admin_id or actor is None or not actor.email_verified:
        raise HTTPException(403, "Acesso não autorizado.")
    memberships = list(db.scalars(select(TenantAdmin).where(
        TenantAdmin.admin_user_id == owner.admin_user_id,
        TenantAdmin.active.is_(True),
    ).with_for_update()))
    if len(memberships) != 1:
        raise HTTPException(409, "Tenant do proprietário não pôde ser resolvido com segurança.")
    tenant_id = memberships[0].tenant_id
    tenant = db.get(Tenant, tenant_id, with_for_update=True)
    if tenant is None or tenant.status != "active" or tenant.lifecycle != "open":
        raise HTTPException(409, "Tenant do proprietário indisponível para conversão.")
    wallet = db.get(TenantCreditWallet, tenant_id, with_for_update=True)
    if wallet is None:
        raise HTTPException(409, "Carteira do proprietário indisponível.")

    previous = db.get(AuditEvent, request_id)
    if previous is not None:
        if (previous.event == _EVENT
                and previous.subject.startswith(f"{actor_admin_id}:{candidate_sha}:")
                and previous.tenant_id == tenant_id and wallet.mode == "finite"):
            return tenant_id
        raise HTTPException(409, "Identificador de conversão já utilizado ou estado divergente.")
    if wallet.mode != "unmetered":
        raise HTTPException(409, "Carteira do proprietário não está no modo esperado.")

    active_uploads = db.scalar(select(func.count(PhotoCreditOperation.id)).where(
        PhotoCreditOperation.tenant_id == tenant_id,
        PhotoCreditOperation.status.in_(("reserved", "reconciliation_required")),
    )) or 0
    open_batches = db.scalar(select(func.count(PrivateUploadBatch.id)).where(
        PrivateUploadBatch.tenant_id == tenant_id, PrivateUploadBatch.status == "open",
    )) or 0
    active_restores = db.scalar(select(func.count(MediaArchiveOperation.id)).where(
        MediaArchiveOperation.tenant_id == tenant_id,
        MediaArchiveOperation.operation_type == "restore",
        MediaArchiveOperation.status.in_(("queued", "processing", "reconciliation_required")),
    )) or 0
    held_recovery_credits = db.scalar(select(func.count(MediaArchiveRecoveryCreditReservation.id)).where(
        MediaArchiveRecoveryCreditReservation.tenant_id == tenant_id,
        MediaArchiveRecoveryCreditReservation.status.in_(("reserved", "reconciliation_required")),
    )) or 0
    active_purchases = db.scalar(select(func.count(MercadoPagoCreditPurchase.id)).where(
        MercadoPagoCreditPurchase.tenant_id == tenant_id,
        MercadoPagoCreditPurchase.active.is_(True),
    )) or 0
    if any((active_uploads, open_batches, active_restores, held_recovery_credits, active_purchases)):
        raise HTTPException(409, "Operações do proprietário exigem conciliação antes da conversão.")
    balance = db.scalar(select(func.coalesce(func.sum(PhotographerCreditEntry.delta), 0)).where(
        PhotographerCreditEntry.tenant_id == tenant_id,
    )) or 0
    if int(balance) < 0:
        raise HTTPException(409, "Histórico da carteira exige conciliação antes da conversão.")

    evidence = {
        "actor": str(actor_admin_id), "tenant": str(tenant_id),
        "request": str(request_id), "candidate_sha": candidate_sha,
        "previous_mode": wallet.mode, "next_mode": "finite",
        "ledger_balance": int(balance), "active_uploads": int(active_uploads),
        "open_batches": int(open_batches), "active_restores": int(active_restores),
        "held_recovery_credits": int(held_recovery_credits),
        "active_purchases": int(active_purchases),
    }
    evidence_hash = sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    wallet.mode = "finite"
    db.add(AuditEvent(
        id=request_id, tenant_id=tenant_id, event=_EVENT,
        subject=f"{actor_admin_id}:{candidate_sha}:{evidence_hash}",
    ))
    db.flush()
    return tenant_id
