"""Transactional data operations for the fixed 0138 release profile."""

from hashlib import sha256
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.auth import AuditEvent, PlatformTenantSignupSetting, Tenant, TenantAdmin, audit
from app.system_monitor.models import PlatformOwner
from app.tenant_hosts import configured_origin_hostname, tenant_for_host
from app.tenant_signup_control import flag_enabled

START = "20261211_0137"
FINAL = "20261213_0138"
MIGRATION_SHA256 = "993e7e61d13157d8f5ea97e61f8c54d9954683e1d972259d05dd83d3d2be11a1"
HOST = "markina.pickyourpic.com.br"
BIND_EVENT = "platform.legacy_owner_host_bound"


class ReleaseRefused(RuntimeError):
    """An exact precondition or verified postcondition did not hold."""


def require(condition, reason):
    if not condition:
        raise ReleaseRefused(reason)


def migration_config(backend: Path):
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    graph = ScriptDirectory.from_config(config)
    revision = graph.get_revision(FINAL)
    require(graph.get_heads() == [FINAL] and revision.down_revision == START
            and not revision.dependencies and not revision.branch_labels, "migration_graph_changed")
    source = Path(revision.path).read_bytes().replace(b"\r\n", b"\n")
    require(sha256(source).hexdigest() == MIGRATION_SHA256, "migration_source_changed")
    return config


def revision_at(connection):
    return tuple(connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars())


def _configure_transaction(connection):
    require(connection.dialect.name == "postgresql" and connection.in_transaction(),
            "postgresql_transaction_required")
    connection.exec_driver_sql("SET LOCAL lock_timeout = '250ms'")
    connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")


def apply_migration(config, connection):
    _configure_transaction(connection)
    connection.exec_driver_sql("LOCK TABLE alembic_version IN EXCLUSIVE MODE NOWAIT")
    require(revision_at(connection) == (START,)
            and not inspect(connection).has_table("platform_tenant_signup_setting"),
            "migration_initial_schema_changed")
    config.attributes["connection"] = connection
    try:
        command.upgrade(config, FINAL)
    finally:
        config.attributes.pop("connection", None)
    settings = connection.exec_driver_sql(
        "SELECT id, enabled FROM platform_tenant_signup_setting",
    ).all()
    constraints = {row["name"] for row in inspect(connection).get_check_constraints("platform_admin_event")}
    require(revision_at(connection) == (FINAL,) and settings == [(1, False)]
            and "ck_platform_admin_tenant_signup_context" in constraints, "migration_postcondition_failed")


def owner_inventory(db: Session, *, receipt: str | None = None):
    require(revision_at(db.connection()) == (FINAL,), "binding_schema_invalid")
    require(configured_origin_hostname() == HOST, "legacy_origin_changed")
    require(not flag_enabled("PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED")
            and not flag_enabled("PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED"), "signup_channels_enabled")
    setting = db.get(PlatformTenantSignupSetting, 1)
    require(setting is not None and setting.enabled is False, "signup_not_closed")
    owner = db.get(PlatformOwner, 1)
    require(owner is not None, "platform_owner_missing")
    memberships = db.scalars(select(Tenant.id).join(TenantAdmin, TenantAdmin.tenant_id == Tenant.id).where(
        TenantAdmin.admin_user_id == owner.admin_user_id, TenantAdmin.active.is_(True),
    )).all()
    require(len(memberships) == 1, "owner_membership_changed")
    target = db.get(Tenant, memberships[0])
    mapped = tenant_for_host(db, HOST)
    require(target.status == "active" and target.lifecycle == "open"
            and mapped is not None and mapped.id == target.id, "legacy_resolution_changed")
    if target.canonical_host is None and target.canonical_host_status is None:
        state = "fallback"
    else:
        require(target.canonical_host == HOST and target.canonical_host_status == "ready" and receipt,
                "host_already_bound")
        prior = db.scalar(select(AuditEvent.id).where(
            AuditEvent.tenant_id == target.id, AuditEvent.event == BIND_EVENT, AuditEvent.subject == receipt,
        ))
        require(prior is not None, "binding_receipt_missing")
        state = "bound"
    return {"hostname": HOST, "tenant": str(target.id), "owner": str(owner.admin_user_id), "state": state}


def bind_owner_host(db: Session, expected: dict, receipt: str):
    import re

    require(isinstance(receipt, str) and re.fullmatch(r"[a-f0-9]{64}", receipt), "binding_receipt_invalid")
    require(set(expected) == {"hostname", "tenant", "owner", "state"} and expected["state"] == "fallback",
            "binding_inventory_invalid")
    _configure_transaction(db.connection())
    db.connection().exec_driver_sql(
        "LOCK TABLE alembic_version, platform_tenant_signup_setting, platform_owner, tenant, tenant_admin "
        "IN SHARE ROW EXCLUSIVE MODE NOWAIT",
    )
    observed = owner_inventory(db, receipt=receipt)
    require({**observed, "state": "fallback"} == expected, "binding_inventory_changed")
    if observed["state"] == "bound":
        return observed
    target = db.get(Tenant, UUID(expected["tenant"]))
    target.canonical_host = HOST
    target.canonical_host_status = "ready"
    audit(db, BIND_EVENT, receipt, tenant_id=target.id)
    db.flush()
    return owner_inventory(db, receipt=receipt)
