"""Map an exact canonical request Host to an active photographer tenant."""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Tenant


class CanonicalHostError(ValueError):
    """The request or configured host is not a canonical public hostname."""


def normalize_canonical_host(value: str) -> str:
    candidate = value.strip()
    if not candidate or any(char.isspace() for char in candidate) or any(char in candidate for char in "/\\@%?#"):
        raise CanonicalHostError("Hostname canônico inválido.")
    try:
        parsed = urlsplit(f"//{candidate}")
        if parsed.hostname is None or parsed.port is not None or parsed.path or parsed.query or parsed.fragment:
            raise ValueError()
        hostname = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except (UnicodeError, ValueError) as exc:
        raise CanonicalHostError("Hostname canônico inválido.") from exc
    if len(hostname) > 253 or "." not in hostname or re.fullmatch(r"[0-9.]+", hostname):
        raise CanonicalHostError("Hostname canônico inválido.")
    labels = hostname.split(".")
    if any(
        not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
        or not re.fullmatch(r"[a-z0-9-]+", label)
        for label in labels
    ):
        raise CanonicalHostError("Hostname canônico inválido.")
    if hostname.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
        raise CanonicalHostError("Hostname canônico inválido.")
    return hostname


def request_hostname(raw_host: str | None) -> str:
    if not raw_host:
        raise CanonicalHostError("Hostname indisponível.")
    candidate = raw_host.strip()
    try:
        parsed = urlsplit(f"//{candidate}")
        port = parsed.port
        if parsed.hostname is None or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError()
        if port not in {None, 443}:
            raise ValueError()
        return normalize_canonical_host(parsed.hostname)
    except (UnicodeError, ValueError) as exc:
        raise CanonicalHostError("Hostname indisponível.") from exc


def tenant_for_host(db: Session, host: str | None) -> Tenant | None:
    try:
        hostname = request_hostname(host)
    except CanonicalHostError:
        return None
    tenant = db.scalar(select(Tenant).where(Tenant.canonical_host == hostname).execution_options(populate_existing=True))
    if tenant:
        return tenant if tenant.status == "active" and tenant.lifecycle != "closed" and tenant.canonical_host_status != "reserved" else None
    try:
        origin_hostname = configured_origin_hostname()
    except CanonicalHostError:
        return None
    if hostname != origin_hostname:
        return None
    active_tenants = db.scalars(select(Tenant).where(Tenant.status == "active")).all()
    if len(active_tenants) != 1 or active_tenants[0].canonical_host is not None or active_tenants[0].lifecycle == "closed":
        return None
    return active_tenants[0]


def wildcard_request_hostname(host: str | None) -> str | None:
    """Identify hosts covered by the commercial ingress, apart from the legacy owner host."""
    from app.photographer_subdomain import BASE_DOMAIN

    try:
        hostname = request_hostname(host)
    except CanonicalHostError:
        return None
    if hostname.endswith(f".{BASE_DOMAIN}") and hostname != f"markina.{BASE_DOMAIN}":
        return hostname
    return None


def ready_wildcard_tenant(db: Session, host: str | None) -> Tenant | None:
    from fastapi import HTTPException

    from app.photographer_subdomain import BASE_DOMAIN, normalize_prefix

    hostname = wildcard_request_hostname(host)
    if not hostname:
        return None
    prefix = hostname.removesuffix(f".{BASE_DOMAIN}")
    try:
        normalize_prefix(prefix)
    except HTTPException:
        return None
    tenant = tenant_for_host(db, hostname)
    if tenant and tenant.canonical_host == hostname and tenant.canonical_host_status == "ready":
        return tenant
    return None


def admin_host_matches(db: Session, host: str | None, tenant: Tenant) -> bool:
    if wildcard_request_hostname(host) is None:
        return True
    addressed = ready_wildcard_tenant(db, host)
    return addressed is not None and addressed.id == tenant.id


def closed_tenant_for_host(db: Session, host: str | None) -> Tenant | None:
    """Resolve somente o host exato usado pelo fluxo de identidade de conta encerrada."""
    try:
        hostname = request_hostname(host)
    except CanonicalHostError:
        return None
    tenant = db.scalar(
        select(Tenant)
        .where(
            Tenant.canonical_host == hostname,
            Tenant.lifecycle == "closed",
            Tenant.canonical_host_status.is_distinct_from("reserved"),
        )
        .execution_options(populate_existing=True)
    )
    return tenant


def tenant_id_for_host(db: Session, host: str | None) -> UUID | None:
    tenant = tenant_for_host(db, host)
    return tenant.id if tenant else None


def configured_origin_hostname() -> str:
    from app.public_origin import PublicOriginError, public_app_origin

    try:
        origin = public_app_origin(os.getenv("APP_ENV", "development"))
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or parsed.port not in {None, 443}:
            raise ValueError()
        return normalize_canonical_host(parsed.hostname or "")
    except (PublicOriginError, ValueError, CanonicalHostError) as exc:
        raise CanonicalHostError("Origem pública HTTPS indisponível.") from exc


def canonical_host_for_tenant(db: Session, tenant: Tenant) -> str | None:
    if tenant.status != "active" or tenant.lifecycle == "closed" or tenant.canonical_host_status == "reserved":
        raise CanonicalHostError("Hostname canônico indisponível.")
    if tenant.canonical_host:
        hostname = normalize_canonical_host(tenant.canonical_host)
        if hostname != tenant.canonical_host:
            raise CanonicalHostError("Hostname canônico indisponível.")
        return hostname
    active_tenants = db.scalars(select(Tenant).where(Tenant.status == "active")).all()
    if len(active_tenants) != 1 or active_tenants[0].id != tenant.id:
        raise CanonicalHostError("Hostname canônico indisponível.")
    try:
        return configured_origin_hostname()
    except CanonicalHostError:
        return None


def purchase_url_for_tenant(db: Session, tenant: Tenant, order_id: UUID) -> str:
    hostname = canonical_host_for_tenant(db, tenant)
    if not hostname:
        raise CanonicalHostError("Hostname canônico indisponível.")
    return f"https://{hostname}/library/purchases#order-{order_id}"


def public_gallery_url_for_tenant(db: Session, tenant: Tenant, parent_gallery_id: UUID) -> str:
    """Build the OTP-protected public gallery URL from the tenant's canonical host."""
    hostname = canonical_host_for_tenant(db, tenant)
    if not hostname:
        raise CanonicalHostError("Hostname canônico indisponível.")
    return f"https://{hostname}/public-galleries/{parent_gallery_id}"
