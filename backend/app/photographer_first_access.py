"""Aviso ao proprietário sobre o primeiro login de um fotógrafo no seu endereço."""

import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin_security import AdminSecurityConfigurationError
from app.auth import AdminUser, AuditEvent, PhotographerSignup, Tenant, now
from app.email_delivery import enqueue_email
from app.system_monitor.models import PlatformOwner
from app.tenant_hosts import wildcard_request_hostname

logger = logging.getLogger(__name__)


def verified_owner_email(db: Session) -> str | None:
    email = db.scalar(
        select(AdminUser.email)
        .join(PlatformOwner, PlatformOwner.admin_user_id == AdminUser.id)
        .where(AdminUser.email_verified.is_(True))
    )
    return email.strip().casefold() if email else None


def notice_key(signup_id: UUID) -> str:
    return f"email:photographer-first-access:{signup_id}"


def queue_first_access_notice(db: Session, admin: AdminUser, tenant: Tenant, host: str | None) -> None:
    hostname = wildcard_request_hostname(host)
    if not hostname or tenant.canonical_host != hostname or tenant.canonical_host_status != "ready":
        return
    activated = db.scalar(select(AuditEvent.id).where(
        AuditEvent.tenant_id == tenant.id,
        AuditEvent.event == "photographer_subdomain.activated_automatically",
        AuditEvent.subject == str(admin.id),
    ).limit(1))
    if activated is None:
        return
    signup_id = db.scalar(select(PhotographerSignup.id).where(
        PhotographerSignup.reserved_admin_id == admin.id,
        PhotographerSignup.activated_tenant_id == tenant.id,
        PhotographerSignup.state == "active",
    ).with_for_update())
    if signup_id is None:
        return
    recipient = verified_owner_email(db)
    if not recipient:
        logger.warning("Aviso de primeiro acesso sem proprietário verificado.")
        return
    try:
        enqueue_email(
            db,
            kind="security_notice",
            source_type="photographer_first_access",
            source_id=str(signup_id),
            recipient=recipient,
            subject="Primeiro acesso de um fotógrafo ao Pick-your-Pic",
            text_body=f"Um fotógrafo entrou pela primeira vez no painel da sua marca.\n\n"
                      f"Endereço da marca: https://{hostname}",
            idempotency_key=notice_key(signup_id),
            expires_at=now() + timedelta(days=1),
        )
    except AdminSecurityConfigurationError:
        logger.warning("Configuração de e-mail indisponível para o aviso de primeiro acesso.")
