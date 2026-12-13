"""Fail-closed ORM inventory for future isolated tenant recovery.

This module classifies model metadata only. It does not copy rows or connect to
a database; shared-row policy and a cycle-safe PostgreSQL loader remain open.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import MetaData, Table
from sqlalchemy.sql.elements import ColumnElement

TENANT_ROOT_TABLE = "tenant"
EXPECTED_TENANT_SCOPED_TABLES = 116
EXPECTED_MODEL_TABLES = 141
EXPECTED_MODEL_TABLES_SHA256 = (
    "fab0ddfc017587c33cc7a8da72591b8a0836b2ddf2e0807598ad18f7667c7849"
)
EXPECTED_FOREIGN_KEYS = 501
EXPECTED_FOREIGN_KEYS_SHA256 = (
    "7cf7d9d2d8a0aa16edb75f203f9e9debb770614e9e4f409b3b5c83719681eb0d"
)

# These are FK targets used by tenant-scoped models, not an approval to copy
# their rows. Recovery must resolve inclusion for each exact referenced key.
SHARED_FK_TARGETS = frozenset(
    {"admin_user", "platform_owner", "photographer_credit_package"}
)

# These model relations have no direct tenant_id and are not referenced by a
# tenant-scoped FK. Their inclusion/exclusion still requires policy review.
GLOBAL_RELATIONS_REQUIRING_POLICY = frozenset(
    {
        "admin_action_token",
        "admin_totp_recovery_code",
        "email_delivery",
        "email_delivery_attempt",
        "facial_embedding_experiment_setting",
        "global_postgresql_backup_operation",
        "global_postgresql_backup_run",
        "installation_operator",
        "media_archive_coordinator",
        "media_archive_recovery_pricing",
        "photographer_signup",
        "photographer_terms_draft",
        "photographer_terms_version",
        "platform_tenant_signup_setting",
        "system_monitor_activity",
        "system_monitor_bucket",
        "system_monitor_grant",
        "system_monitor_incident",
        "system_monitor_sample",
        "system_monitor_transition",
        "system_monitor_worker",
    }
)


class TenantRecoveryInventoryError(ValueError):
    """The current model graph is not the reviewed recovery inventory."""


@dataclass(frozen=True)
class TenantRecoveryModelInventory:
    tenant_scoped_tables: tuple[str, ...]
    tenant_root_table: str
    shared_fk_targets: tuple[str, ...]
    global_relations_requiring_policy: tuple[str, ...]
    model_tables_sha256: str
    foreign_keys_sha256: str


def _model_table_fingerprint(metadata: MetaData) -> str:
    names = sorted(metadata.tables)
    return hashlib.sha256(("\n".join(names) + "\n").encode("utf-8")).hexdigest()


def _foreign_key_inventory(metadata: MetaData) -> tuple[int, str, set[str]]:
    entries: list[str] = []
    tenant_fk_targets: set[str] = set()
    for table in metadata.tables.values():
        for constraint in table.foreign_key_constraints:
            elements = tuple(constraint.elements)
            local = ",".join(element.parent.name for element in elements)
            remote = ",".join(
                f"{element.column.table.fullname}.{element.column.name}"
                for element in elements
            )
            entries.append(f"{table.fullname}({local})->{remote}")
            if "tenant_id" in table.c:
                target = elements[0].column.table
                if "tenant_id" not in target.c and target.name != TENANT_ROOT_TABLE:
                    tenant_fk_targets.add(target.name)
    fingerprint = hashlib.sha256(
        ("\n".join(sorted(entries)) + "\n").encode("utf-8")
    ).hexdigest()
    return len(entries), fingerprint, tenant_fk_targets


def inspect_tenant_recovery_model(metadata: MetaData) -> TenantRecoveryModelInventory:
    """Classify only the reviewed model graph; reject drift and unknown tables."""
    names = set(metadata.tables)
    model_fingerprint = _model_table_fingerprint(metadata)
    if len(names) != EXPECTED_MODEL_TABLES or model_fingerprint != EXPECTED_MODEL_TABLES_SHA256:
        raise TenantRecoveryInventoryError("model_table_inventory_changed")

    tenant_scoped = tuple(
        sorted(name for name, table in metadata.tables.items() if "tenant_id" in table.c)
    )
    if len(tenant_scoped) != EXPECTED_TENANT_SCOPED_TABLES:
        raise TenantRecoveryInventoryError("tenant_scoped_table_inventory_changed")

    table_without_tenant = names - set(tenant_scoped)
    if TENANT_ROOT_TABLE not in table_without_tenant:
        raise TenantRecoveryInventoryError("tenant_root_missing")

    fk_count, fk_fingerprint, referenced_shared = _foreign_key_inventory(metadata)
    if fk_count != EXPECTED_FOREIGN_KEYS or fk_fingerprint != EXPECTED_FOREIGN_KEYS_SHA256:
        raise TenantRecoveryInventoryError("foreign_key_inventory_changed")
    if referenced_shared != set(SHARED_FK_TARGETS):
        raise TenantRecoveryInventoryError("shared_fk_target_inventory_changed")

    expected_unscoped = (
        {TENANT_ROOT_TABLE}
        | set(SHARED_FK_TARGETS)
        | set(GLOBAL_RELATIONS_REQUIRING_POLICY)
    )
    if table_without_tenant != expected_unscoped:
        raise TenantRecoveryInventoryError("unscoped_table_classification_incomplete")

    return TenantRecoveryModelInventory(
        tenant_scoped_tables=tenant_scoped,
        tenant_root_table=TENANT_ROOT_TABLE,
        shared_fk_targets=tuple(sorted(referenced_shared)),
        global_relations_requiring_policy=tuple(
            sorted(GLOBAL_RELATIONS_REQUIRING_POLICY)
        ),
        model_tables_sha256=model_fingerprint,
        foreign_keys_sha256=fk_fingerprint,
    )


def tenant_row_scope(table: Table, tenant_id: object) -> ColumnElement[bool]:
    """Return the only safe row filter for a scoped table or the tenant root."""
    if table.name != TENANT_ROOT_TABLE and "tenant_id" not in table.c:
        raise TenantRecoveryInventoryError("relation_requires_shared_row_policy")
    if table.name == TENANT_ROOT_TABLE:
        return table.c.id == tenant_id
    return table.c.tenant_id == tenant_id
