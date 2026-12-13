"""Estado global e prontidão configuracional do ingresso de fotógrafos."""

import os
from typing import Literal
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin_security import AdminSecurityConfigurationError, sensitive_payload_key
from app.auth import PlatformTenantSignupSetting, Tenant, TenantAdmin
from app.email_delivery import (
    EmailConfigurationError,
    additional_public_app_origins,
    email_channel_payload,
    public_app_origin,
)
from app.photographer_turnstile import configured_hostname
from app.photographer_turnstile import settings_from_environment as turnstile_settings
from app.system_monitor.models import PlatformOwner
from app.tenant_hosts import (
    CanonicalHostError,
    configured_origin_hostname,
    normalize_canonical_host,
    request_hostname,
)

SignupBlocker = Literal[
    "release", "canonical_host", "turnstile", "email_delivery", "retention", "recovery", "owner_hostname",
]


def flag_enabled(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() == "true"


def signup_otp_enabled() -> bool:
    return flag_enabled("PHOTOGRAPHER_SIGNUP_EMAIL_DELIVERY_ENABLED")


def signup_retention_enabled() -> bool:
    return flag_enabled("PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED")


def _public_hosts() -> set[str]:
    try:
        canonical = configured_origin_hostname()
        origins = (public_app_origin(), *additional_public_app_origins())
        return {canonical} | {
            request_hostname(origin.netloc)
            for origin in map(urlsplit, origins)
            if origin.port in {None, 443}
        }
    except (CanonicalHostError, EmailConfigurationError, ValueError):
        return set()


def signup_hostname() -> str | None:
    try:
        host = configured_hostname()
    except (RuntimeError, ValueError):
        return None
    return host if host in _public_hosts() else None


def recovery_hosts() -> set[str]:
    if os.getenv("APP_ENV") != "production" or not flag_enabled("PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED"):
        return set()
    try:
        sensitive_payload_key()
    except AdminSecurityConfigurationError:
        return set()
    return _public_hosts() if email_channel_payload()["status"] == "ready" else set()


def owner_hostname_ready(db: Session) -> bool:
    # Com dois tenants ativos, a rota pública deixa de usar o fallback da instalação.
    host = db.scalar(
        select(Tenant.canonical_host)
        .join(TenantAdmin, TenantAdmin.tenant_id == Tenant.id)
        .join(PlatformOwner, PlatformOwner.admin_user_id == TenantAdmin.admin_user_id)
        .where(
            PlatformOwner.singleton == 1,
            TenantAdmin.active.is_(True),
            Tenant.status == "active",
            Tenant.lifecycle != "closed",
            Tenant.canonical_host_status == "ready",
        )
    )
    if not host:
        return False
    try:
        return normalize_canonical_host(host) == host
    except CanonicalHostError:
        return False


def signup_blocker(db: Session | None = None) -> SignupBlocker | None:
    if os.getenv("APP_ENV") != "production" or not flag_enabled("PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED"):
        return "release"
    try:
        if not turnstile_settings():
            return "turnstile"
    except (RuntimeError, ValueError):
        return "turnstile"
    if not signup_hostname():
        return "canonical_host"
    if not signup_otp_enabled() or email_channel_payload()["status"] != "ready":
        return "email_delivery"
    if not signup_retention_enabled():
        return "retention"
    if not recovery_hosts():
        return "recovery"
    if db is not None and not owner_hostname_ready(db):
        return "owner_hostname"
    return None


def load_signup_setting(
    db: Session, *, lock: Literal["shared", "exclusive"] | None = None,
) -> PlatformTenantSignupSetting | None:
    query = select(PlatformTenantSignupSetting).where(PlatformTenantSignupSetting.id == 1)
    if lock:
        query = query.with_for_update(read=lock == "shared")
    return db.scalar(query.execution_options(populate_existing=True))
