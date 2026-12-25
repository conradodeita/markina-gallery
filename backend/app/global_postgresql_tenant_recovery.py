"""Selective tenant replacement inside explicitly marked local PostgreSQL targets.

This module never chooses or creates a database. Callers must provide the
run-scoped source and disposable target created by the protected isolator.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

import sqlalchemy as sa
from sqlalchemy import MetaData, Table, and_, delete, insert, inspect, literal, select, text
from sqlalchemy.engine import Connection, Engine

from app.auth import Base
from app.global_postgresql_backup import PINNED_POSTGRESQL_MAJOR
from app.global_postgresql_tenant_recovery_inventory import (
    SHARED_FK_TARGETS,
    TENANT_ROOT_TABLE,
    TenantRecoveryInventoryError,
    inspect_tenant_recovery_model,
    tenant_row_scope,
)

_BATCH_SIZE = 250
_ALLOWED_EXTRA_TABLES = frozenset({"alembic_version"})
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_MIGRATED_SCHEMA_REVISIONS = {
    ("20261130_0131",), ("20261130_0132",), ("20261201_0133",), ("20261204_0134",), ("20261213_0138",),
}
_MIGRATED_MISSING_FKS = (
    (
        "tenant_closure_request",
        ("requested_by", "tenant_id"),
        "tenant_admin",
        ("admin_user_id", "tenant_id"),
    ),
    (
        "provider_payment_correction",
        ("actor_admin_id", "tenant_id"),
        "tenant_admin",
        ("admin_user_id", "tenant_id"),
    ),
    (
        "gallery_reopening_request",
        ("photo_folder_id", "tenant_id"),
        "photo_folder",
        ("id", "tenant_id"),
    ),
)


class TenantRecoveryError(ValueError):
    """Selective recovery rejected an unsafe or inconsistent target."""


@dataclass(frozen=True, order=True)
class RelationDigest:
    table: str
    scope: str
    row_count: int
    sha256: str


@dataclass(frozen=True)
class TenantRecoveryResult:
    execution_id: str
    attempt: int
    copied_rows: tuple[tuple[str, int], ...]
    selected_digests: tuple[RelationDigest, ...]
    preserved_digests: tuple[RelationDigest, ...]
    validated_foreign_keys: int


@dataclass(frozen=True)
class TenantRecoveryPlan:
    metadata: MetaData
    tenant_root: Table
    tenant_tables: tuple[Table, ...]
    shared_targets: frozenset[str]
    global_tables: tuple[Table, ...]


def _plan_from_metadata(metadata: MetaData, *, verify_model: bool) -> TenantRecoveryPlan:
    if verify_model:
        inventory = inspect_tenant_recovery_model(metadata)
        tenant_names = inventory.tenant_scoped_tables
        shared_names = frozenset(inventory.shared_fk_targets)
        global_names = inventory.global_relations_requiring_policy
    else:
        tenant_names = tuple(
            sorted(
                name
                for name, table in metadata.tables.items()
                if name != TENANT_ROOT_TABLE and "tenant_id" in table.c
            )
        )
        shared_names = frozenset(SHARED_FK_TARGETS & set(metadata.tables))
        global_names = tuple(
            sorted(
                name
                for name, table in metadata.tables.items()
                if name != TENANT_ROOT_TABLE
                and "tenant_id" not in table.c
                and name not in shared_names
            )
        )
    if TENANT_ROOT_TABLE not in metadata.tables:
        raise TenantRecoveryError("tenant_root_missing")
    return TenantRecoveryPlan(
        metadata=metadata,
        tenant_root=metadata.tables[TENANT_ROOT_TABLE],
        tenant_tables=tuple(metadata.tables[name] for name in tenant_names),
        shared_targets=frozenset(shared_names),
        global_tables=tuple(metadata.tables[name] for name in global_names),
    )


def build_tenant_recovery_plan() -> TenantRecoveryPlan:
    """Build a plan only from the complete, fingerprinted application model."""
    return _plan_from_metadata(Base.metadata, verify_model=True)


def _execution_token(execution_id: str | uuid.UUID, attempt: int) -> tuple[str, int]:
    try:
        token = uuid.UUID(str(execution_id)).hex
    except (ValueError, AttributeError, TypeError) as exc:
        raise TenantRecoveryError("invalid_execution_id") from exc
    if type(attempt) is not int or attempt < 1 or attempt > 999_999:
        raise TenantRecoveryError("invalid_execution_attempt")
    return token, attempt


def _expected_database_name(kind: str, token: str, attempt: int) -> str:
    return f"pyp_tenant_recovery_{kind}_{token}_{attempt}"


def _expected_marker(kind: str, token: str, attempt: int) -> str:
    return f"pyp-tenant-recovery:{token}:{attempt}:{kind}"


def _verify_local_url(engine: Engine) -> None:
    if not engine.url.drivername.startswith("postgresql"):
        raise TenantRecoveryError("postgresql_only")
    host = engine.url.host
    if host is not None and host.lower() not in _LOCAL_HOSTS:
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise TenantRecoveryError("non_local_database_url")
        except ValueError as exc:
            raise TenantRecoveryError("non_local_database_url") from exc


def _verify_database_envelope(
    connection: Connection,
    engine: Engine,
    *,
    kind: str,
    token: str,
    attempt: int,
) -> str:
    _verify_local_url(engine)
    expected_name = _expected_database_name(kind, token, attempt)
    if engine.url.database != expected_name:
        raise TenantRecoveryError("database_name_not_run_scoped")
    expected_marker = _expected_marker(kind, token, attempt)
    row = (
        connection.execute(
            text(
                """
            SELECT current_database() AS database_name,
                   inet_server_addr()::text AS server_address,
                   current_setting('server_version_num')::integer AS server_version_num,
                   current_setting('application_name') AS application_name,
                   shobj_description(database_row.oid, 'pg_database') AS database_comment
            FROM pg_database AS database_row
            WHERE database_row.datname = current_database()
            """
            )
        )
        .mappings()
        .one()
    )
    if row["database_name"] != expected_name:
        raise TenantRecoveryError("database_identity_mismatch")
    if row["database_comment"] != expected_marker:
        raise TenantRecoveryError("database_marker_mismatch")
    if row["application_name"] != expected_marker:
        raise TenantRecoveryError("connection_marker_mismatch")
    if row["server_address"] is not None:
        try:
            if not ipaddress.ip_interface(row["server_address"]).ip.is_loopback:
                raise TenantRecoveryError("non_local_database_server")
        except ValueError as exc:
            raise TenantRecoveryError("non_local_database_server") from exc
    major = row["server_version_num"] // 10_000
    if major != PINNED_POSTGRESQL_MAJOR:
        raise TenantRecoveryError("unsupported_postgresql_major")
    return expected_name


def _expected_fk_edges(metadata: MetaData) -> Counter[tuple[Any, ...]]:
    edges: Counter[tuple[Any, ...]] = Counter()
    for table in metadata.tables.values():
        if table.schema not in (None, "public"):
            raise TenantRecoveryError("unsupported_schema")
        for constraint in table.foreign_key_constraints:
            elements = tuple(constraint.elements)
            edges[
                (
                    table.name,
                    tuple(element.parent.name for element in elements),
                    elements[0].column.table.name,
                    tuple(element.column.name for element in elements),
                )
            ] += 1
    return edges


def _database_schema_signature(connection: Connection, plan: TenantRecoveryPlan) -> tuple[Any, ...]:
    inspector = inspect(connection)
    actual_tables = set(inspector.get_table_names(schema="public"))
    expected_tables = set(plan.metadata.tables)
    extras = actual_tables - expected_tables
    missing = expected_tables - actual_tables
    if missing or extras - _ALLOWED_EXTRA_TABLES:
        raise TenantRecoveryError("database_relation_inventory_mismatch")

    columns: list[tuple[str, tuple[tuple[str, bool, str], ...], tuple[str, ...]]] = []
    actual_fk_edges: Counter[tuple[Any, ...]] = Counter()
    for table_name in sorted(expected_tables):
        model_table = plan.metadata.tables[table_name]
        actual_columns = inspector.get_columns(table_name, schema="public")
        actual_column_names = {column["name"] for column in actual_columns}
        if actual_column_names != set(model_table.c.keys()):
            raise TenantRecoveryError("database_column_inventory_mismatch")
        column_signature: list[tuple[str, bool, str]] = []
        for column in actual_columns:
            model_column = model_table.c[column["name"]]
            model_type = model_column.type.compile(dialect=connection.dialect)
            actual_type = column["type"].compile(dialect=connection.dialect)
            # PostgreSQL reflects an unqualified FLOAT as DOUBLE PRECISION.
            if model_type == "FLOAT":
                model_type = "DOUBLE PRECISION"
            if model_type != actual_type or model_column.nullable != column["nullable"]:
                raise TenantRecoveryError("database_column_definition_mismatch")
            column_signature.append((column["name"], column["nullable"], actual_type))
        actual_pk = tuple(
            inspector.get_pk_constraint(table_name, schema="public").get("constrained_columns", [])
            or ()
        )
        model_pk = tuple(column.name for column in model_table.primary_key.columns)
        if actual_pk != model_pk:
            raise TenantRecoveryError("database_primary_key_mismatch")
        columns.append((table_name, tuple(column_signature), actual_pk))
        for foreign_key in inspector.get_foreign_keys(table_name, schema="public"):
            if foreign_key.get("referred_schema") not in (None, "public"):
                raise TenantRecoveryError("foreign_key_schema_not_allowlisted")
            actual_fk_edges[
                (
                    table_name,
                    tuple(foreign_key["constrained_columns"]),
                    foreign_key["referred_table"],
                    tuple(foreign_key["referred_columns"]),
                )
            ] += 1
    alembic_version = ()
    if "alembic_version" in extras:
        alembic_columns = inspector.get_columns("alembic_version", schema="public")
        if {column["name"] for column in alembic_columns} != {"version_num"}:
            raise TenantRecoveryError("alembic_version_shape_mismatch")
        alembic_version = tuple(
            row[0]
            for row in connection.execute(
                text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
            )
        )
    expected = _expected_fk_edges(plan.metadata)
    supplemental = ()
    if actual_fk_edges != expected:
        if (
            alembic_version not in _MIGRATED_SCHEMA_REVISIONS
            or actual_fk_edges - expected
            or expected - actual_fk_edges != Counter(_MIGRATED_MISSING_FKS)
        ):
            raise TenantRecoveryError("database_foreign_key_inventory_mismatch")
        supplemental = _MIGRATED_MISSING_FKS
    return (
        tuple(sorted(actual_tables)),
        tuple(columns),
        tuple(sorted(actual_fk_edges.items())),
        alembic_version,
        supplemental,
    )


def _validate_supplemental_fks(
    connection: Connection,
    metadata: MetaData,
    edges: tuple[tuple[str, tuple[str, ...], str, tuple[str, ...]], ...],
) -> None:
    for child_name, child_keys, parent_name, parent_keys in edges:
        child, parent = metadata.tables[child_name], metadata.tables[parent_name]
        parent_exists = (
            select(literal(1))
            .select_from(parent)
            .where(
                *(parent.c[p] == child.c[c] for c, p in zip(child_keys, parent_keys, strict=True))
            )
            .exists()
        )
        orphan = (
            select(literal(1))
            .select_from(child)
            .where(*(child.c[c].is_not(None) for c in child_keys), ~parent_exists)
            .limit(1)
        )
        if connection.execute(orphan).first() is not None:
            raise TenantRecoveryError("supplemental_foreign_key_violation")


def _foreign_key_states(
    connection: Connection, expected_count: int
) -> tuple[tuple[str, str, bool, bool, bool], ...]:
    rows = connection.execute(
        text(
            """
            SELECT relation.relname AS table_name,
                   constraint_row.conname AS constraint_name,
                   constraint_row.condeferrable AS is_deferrable,
                   constraint_row.condeferred AS initially_deferred,
                   constraint_row.convalidated AS is_validated
            FROM pg_constraint AS constraint_row
            JOIN pg_class AS relation ON relation.oid = constraint_row.conrelid
            JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
            WHERE constraint_row.contype = 'f' AND namespace.nspname = 'public'
            ORDER BY relation.relname, constraint_row.conname
            """
        )
    )
    states = tuple(
        (
            row.table_name,
            row.constraint_name,
            row.is_deferrable,
            row.initially_deferred,
            row.is_validated,
        )
        for row in rows
    )
    if len(states) != expected_count or not all(state[4] for state in states):
        raise TenantRecoveryError("foreign_key_validation_state_invalid")
    return states


def _quote_table(connection: Connection, table_name: str) -> str:
    preparer = connection.dialect.identifier_preparer
    return f"{preparer.quote_schema('public')}.{preparer.quote(table_name)}"


def _tenant_delete_order(plan):
    """RESTRICT checks remain immediate even on deferrable PostgreSQL FKs."""
    tables = {table.name: table for table in plan.tenant_tables}
    children = {name: set() for name in tables}
    for child in tables.values():
        for constraint in child.foreign_key_constraints:
            if (constraint.ondelete or "").upper() != "RESTRICT":
                continue
            parent = next(iter(constraint.elements)).column.table.name
            if parent in tables:
                children[parent].add(child.name)
    result = []
    remaining = set(tables)
    while remaining:
        ready = sorted(name for name in remaining if not children[name] & remaining)
        if not ready:
            raise TenantRecoveryError("restrict_foreign_key_cycle")
        result.extend(tables[name] for name in ready)
        remaining.difference_update(ready)
    return tuple(result)


_RECOVERY_DELETE_TRIGGERS = frozenset({
    ("media_archive_event", "media_archive_event_immutable"),
    ("media_archive_recovery_credit_allocation_event", "media_archive_recovery_credit_allocation_immutable"),
    ("media_archive_recovery_credit_reservation", "media_archive_recovery_reservation_identity"),
    ("media_archive_recovery_request", "media_archive_recovery_request_immutable"),
    ("mercadopago_credit_purchase_event", "tr_credit_purchase_event_append_only"),
    ("photo_credit_operation_event", "tr_photo_credit_operation_event_append_only"),
    ("photographer_credit_allocation_event", "tr_photographer_credit_allocation_event_append_only"),
    ("photographer_credit_entry", "tr_photographer_credit_entry_append_only"),
    ("photographer_terms_acceptance", "photographer_terms_immutable"),
    ("platform_admin_event", "platform_admin_event_immutable"),
})


def _user_trigger_states(connection):
    return tuple(tuple(row) for row in connection.execute(text("""
        SELECT c.relname, t.tgname, t.tgenabled::text,
               (t.tgtype::int & 8) <> 0 AS handles_delete,
               md5(pg_get_triggerdef(t.oid) || pg_get_functiondef(t.tgfoid))
        FROM pg_trigger t
        JOIN pg_class c ON c.oid=t.tgrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND NOT t.tgisinternal
        ORDER BY c.relname, t.tgname
    """)))


def _recovery_delete_triggers(plan, states):
    tenant_names = {table.name for table in plan.tenant_tables}
    selected = tuple(state for state in states if state[0] in tenant_names and state[3])
    if any((state[0], state[1]) not in _RECOVERY_DELETE_TRIGGERS or state[2] not in {"O", "D", "R", "A"}
           for state in selected):
        raise TenantRecoveryError("unreviewed_delete_trigger")
    return selected


def _set_recovery_trigger_modes(connection, states, *, suspended):
    modes = {"O": "ENABLE", "D": "DISABLE", "R": "ENABLE REPLICA", "A": "ENABLE ALWAYS"}
    for table, trigger, original_mode, _handles_delete, _digest in states:
        quoted_trigger = connection.dialect.identifier_preparer.quote(trigger)
        mode = "DISABLE" if suspended else modes[original_mode]
        connection.exec_driver_sql(f"ALTER TABLE {_quote_table(connection, table)} {mode} TRIGGER {quoted_trigger}")


def _set_constraints_deferrable(
    connection: Connection,
    states: tuple[tuple[str, str, bool, bool, bool], ...],
) -> None:
    for table_name, constraint_name, _, _, _ in states:
        quoted_constraint = connection.dialect.identifier_preparer.quote(constraint_name)
        connection.exec_driver_sql(
            f"ALTER TABLE {_quote_table(connection, table_name)} "
            f"ALTER CONSTRAINT {quoted_constraint} DEFERRABLE INITIALLY DEFERRED"
        )


def _restore_constraint_modes(
    connection: Connection,
    states: tuple[tuple[str, str, bool, bool, bool], ...],
) -> None:
    for table_name, constraint_name, is_deferrable, initially_deferred, _ in states:
        quoted_constraint = connection.dialect.identifier_preparer.quote(constraint_name)
        if not is_deferrable:
            mode = "NOT DEFERRABLE"
        else:
            initial = "DEFERRED" if initially_deferred else "IMMEDIATE"
            mode = f"DEFERRABLE INITIALLY {initial}"
        connection.exec_driver_sql(
            f"ALTER TABLE {_quote_table(connection, table_name)} "
            f"ALTER CONSTRAINT {quoted_constraint} {mode}"
        )


def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"base64": base64.b64encode(bytes(value)).decode("ascii")}
    raise TypeError(f"unsupported canonical value type: {type(value).__name__}")


def _feed_digest(digest: Any, row: Any) -> None:
    encoded = json.dumps(
        dict(row),
        default=_json_default,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    digest.update(len(encoded).to_bytes(8, "big"))
    digest.update(encoded)


def _digest_rows(
    connection: Connection,
    table: Table,
    where_clause: Any,
    *,
    scope: str,
) -> RelationDigest:
    primary_key = tuple(table.primary_key.columns)
    if not primary_key:
        raise TenantRecoveryError("relation_without_primary_key")
    statement = select(table).where(where_clause).order_by(*primary_key)
    digest = hashlib.sha256()
    count = 0
    for row in connection.execute(statement).mappings():
        _feed_digest(digest, row)
        count += 1
    return RelationDigest(table.name, scope, count, digest.hexdigest())


def _tenant_group_digests(
    connection: Connection,
    table: Table,
    tenant_id: Any,
) -> tuple[RelationDigest, ...]:
    if "tenant_id" not in table.c:
        return ()
    primary_key = tuple(table.primary_key.columns)
    if not primary_key:
        raise TenantRecoveryError("relation_without_primary_key")
    statement = (
        select(table)
        .where(table.c.tenant_id.is_distinct_from(tenant_id))
        .order_by(table.c.tenant_id, *primary_key)
    )
    groups: dict[str, tuple[Any, int]] = {}
    for row in connection.execute(statement).mappings():
        key = json.dumps(row["tenant_id"], default=_json_default, sort_keys=True)
        if key not in groups:
            groups[key] = (hashlib.sha256(), 0)
        digest, count = groups[key]
        _feed_digest(digest, row)
        groups[key] = (digest, count + 1)
    return tuple(
        sorted(
            RelationDigest(
                table.name,
                f"tenant:{hashlib.sha256(key.encode('utf-8')).hexdigest()}",
                count,
                digest.hexdigest(),
            )
            for key, (digest, count) in groups.items()
        )
    )


def _root_group_digests(
    connection: Connection,
    table: Table,
    tenant_id: Any,
) -> tuple[RelationDigest, ...]:
    primary_key = tuple(table.primary_key.columns)
    statement = (
        select(table)
        .where(table.c.id.is_distinct_from(tenant_id))
        .order_by(table.c.id, *primary_key)
    )
    groups: dict[str, tuple[Any, int]] = {}
    for row in connection.execute(statement).mappings():
        key = json.dumps(row["id"], default=_json_default, sort_keys=True)
        if key not in groups:
            groups[key] = (hashlib.sha256(), 0)
        digest, count = groups[key]
        _feed_digest(digest, row)
        groups[key] = (digest, count + 1)
    return tuple(
        sorted(
            RelationDigest(
                table.name,
                f"tenant:{hashlib.sha256(key.encode('utf-8')).hexdigest()}",
                count,
                digest.hexdigest(),
            )
            for key, (digest, count) in groups.items()
        )
    )


def _preserved_digests(
    connection: Connection,
    plan: TenantRecoveryPlan,
    tenant_id: Any,
    *,
    has_alembic_version: bool,
) -> tuple[RelationDigest, ...]:
    digests: list[RelationDigest] = []
    for table in plan.tenant_tables:
        digests.extend(_tenant_group_digests(connection, table, tenant_id))
    digests.extend(_root_group_digests(connection, plan.tenant_root, tenant_id))
    global_names = set(plan.shared_targets)
    global_names.update(table.name for table in plan.global_tables)
    if has_alembic_version:
        global_names.add("alembic_version")
    for name in sorted(global_names):
        table = (
            plan.metadata.tables[name]
            if name in plan.metadata.tables
            else sa.Table(name, MetaData(), schema="public", autoload_with=connection)
        )
        digests.append(_digest_rows(connection, table, sa.true(), scope="global"))
    return tuple(sorted(digests))


def _selected_digests(
    connection: Connection, plan: TenantRecoveryPlan, tenant_id: Any
) -> tuple[RelationDigest, ...]:
    selected = [
        _digest_rows(
            connection,
            plan.tenant_root,
            tenant_row_scope(plan.tenant_root, tenant_id),
            scope="requested-tenant",
        )
    ]
    if selected[0].row_count != 1:
        raise TenantRecoveryError("source_tenant_missing")
    selected.extend(
        _digest_rows(
            connection,
            table,
            tenant_row_scope(table, tenant_id),
            scope="requested-tenant",
        )
        for table in plan.tenant_tables
    )
    return tuple(sorted(selected))


def _fetch_fk_parent(
    connection: Connection,
    table: Table,
    constraint: Any,
    row: Any,
) -> Any | None:
    predicates = []
    for element in constraint.elements:
        value = row[element.parent.name]
        if value is None:
            return None
        predicates.append(element.column == value)
    return connection.execute(select(table).where(and_(*predicates))).mappings().one_or_none()


def _validate_selected_row_closure(
    source: Connection,
    target: Connection,
    plan: TenantRecoveryPlan,
    tenant_id: Any,
) -> None:
    direct_names = {table.name for table in plan.tenant_tables}
    for table in (plan.tenant_root, *plan.tenant_tables):
        if table.name == plan.tenant_root.name:
            statement = select(table).where(table.c.id == tenant_id)
        else:
            statement = select(table).where(tenant_row_scope(table, tenant_id))
        for row in source.execute(statement).mappings():
            for constraint in table.foreign_key_constraints:
                elements = tuple(constraint.elements)
                remote = elements[0].column.table
                values = tuple(row[element.parent.name] for element in elements)
                if any(value is None for value in values):
                    continue
                source_parent = _fetch_fk_parent(source, remote, constraint, row)
                if source_parent is None:
                    raise TenantRecoveryError("source_foreign_key_parent_missing")
                if remote.name == plan.tenant_root.name:
                    if source_parent["id"] != tenant_id:
                        raise TenantRecoveryError("source_cross_tenant_reference")
                elif remote.name in direct_names:
                    if source_parent["tenant_id"] != tenant_id:
                        raise TenantRecoveryError("source_cross_tenant_reference")
                elif remote.name in plan.shared_targets:
                    target_parent = _fetch_fk_parent(target, remote, constraint, row)
                    if target_parent is None:
                        raise TenantRecoveryError("shared_parent_missing_from_target")
                    if dict(source_parent) != dict(target_parent):
                        raise TenantRecoveryError("shared_parent_differs_from_target")
                else:
                    raise TenantRecoveryError("foreign_key_target_policy_missing")


def _check_cross_tenant_target_references(
    connection: Connection,
    plan: TenantRecoveryPlan,
    tenant_id: Any,
) -> None:
    replaceable = {plan.tenant_root.name} | {table.name for table in plan.tenant_tables}
    for child in plan.metadata.tables.values():
        for constraint in child.foreign_key_constraints:
            elements = tuple(constraint.elements)
            parent = elements[0].column.table
            if parent.name not in replaceable:
                continue
            parent_alias = parent.alias()
            join_condition = and_(
                *(
                    child.c[element.parent.name] == parent_alias.c[element.column.name]
                    for element in elements
                )
            )
            if parent.name == plan.tenant_root.name:
                parent_scope = parent_alias.c.id == tenant_id
            else:
                parent_scope = parent_alias.c.tenant_id == tenant_id
            if child.name == plan.tenant_root.name:
                unselected_child = child.c.id.is_distinct_from(tenant_id)
            elif "tenant_id" in child.c:
                unselected_child = child.c.tenant_id.is_distinct_from(tenant_id)
            else:
                unselected_child = sa.true()
            statement = (
                select(literal(1))
                .select_from(child.join(parent_alias, join_condition))
                .where(parent_scope, unselected_child)
                .limit(1)
            )
            if connection.execute(statement).first() is not None:
                raise TenantRecoveryError("target_has_cross_tenant_reference")


def _copy_table_rows(
    source: Connection,
    target: Connection,
    table: Table,
    tenant_id: Any,
) -> int:
    primary_key = tuple(table.primary_key.columns)
    statement = select(table).where(tenant_row_scope(table, tenant_id)).order_by(*primary_key)
    result = source.execute(statement).mappings()
    copied = 0
    while batch := result.fetchmany(_BATCH_SIZE):
        target.execute(insert(table), [dict(row) for row in batch])
        copied += len(batch)
    return copied


def recover_tenant_on_isolated_target(
    source_engine: Engine,
    target_engine: Engine,
    *,
    tenant_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    attempt: int,
) -> TenantRecoveryResult:
    """Replace one tenant on a marked local target, leaving every other scope intact."""
    return _recover_tenant_on_isolated_target(
        source_engine,
        target_engine,
        tenant_id=tenant_id,
        execution_id=execution_id,
        attempt=attempt,
        plan=build_tenant_recovery_plan(),
    )


def _recover_tenant_on_isolated_target(
    source_engine: Engine,
    target_engine: Engine,
    *,
    tenant_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    attempt: int,
    plan: TenantRecoveryPlan,
) -> TenantRecoveryResult:
    """Internal engine used by the full model entrypoint and reduced PG fixture."""
    token, attempt = _execution_token(execution_id, attempt)
    try:
        requested_tenant = uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise TenantRecoveryError("invalid_tenant_id") from exc
    _verify_local_url(source_engine)
    _verify_local_url(target_engine)
    if source_engine.url.database == target_engine.url.database:
        raise TenantRecoveryError("source_and_target_must_differ")

    source_connection = source_engine.connect().execution_options(isolation_level="REPEATABLE READ")
    target_connection = target_engine.connect()
    try:
        with source_connection.begin():
            source_connection.exec_driver_sql(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
            )
            _verify_database_envelope(
                source_connection,
                source_engine,
                kind="source",
                token=token,
                attempt=attempt,
            )
            source_signature = _database_schema_signature(source_connection, plan)
            expected_fk_count = sum(count for _, count in source_signature[2])
            source_fk_states = _foreign_key_states(source_connection, expected_fk_count)
            source_selected = _selected_digests(source_connection, plan, requested_tenant)
            source_alembic = (
                tuple(
                    value
                    for value in source_connection.execute(
                        text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
                    )
                )
                if "alembic_version" in source_signature[0]
                else ()
            )

            with target_connection.begin():
                _verify_database_envelope(
                    target_connection,
                    target_engine,
                    kind="target",
                    token=token,
                    attempt=attempt,
                )
                target_signature = _database_schema_signature(target_connection, plan)
                if source_signature != target_signature:
                    raise TenantRecoveryError("source_target_schema_differs")
                source_triggers = _user_trigger_states(source_connection)
                if source_triggers != _user_trigger_states(target_connection):
                    raise TenantRecoveryError("source_target_trigger_inventory_differs")
                recovery_triggers = _recovery_delete_triggers(plan, source_triggers)
                target_fk_states = _foreign_key_states(target_connection, expected_fk_count)
                if source_fk_states != target_fk_states:
                    raise TenantRecoveryError("source_target_constraint_modes_differ")
                target_alembic = (
                    tuple(
                        value
                        for value in target_connection.execute(
                            text(
                                "SELECT version_num FROM public.alembic_version ORDER BY version_num"
                            )
                        )
                    )
                    if "alembic_version" in target_signature[0]
                    else ()
                )
                if source_alembic != target_alembic:
                    raise TenantRecoveryError("source_target_alembic_head_differs")

                actual_tables = source_signature[0]
                lock_names = sorted(actual_tables)
                if lock_names:
                    target_connection.exec_driver_sql(
                        "LOCK TABLE "
                        + ", ".join(_quote_table(target_connection, name) for name in lock_names)
                        + " IN ACCESS EXCLUSIVE MODE"
                    )
                _validate_selected_row_closure(
                    source_connection, target_connection, plan, requested_tenant
                )
                _check_cross_tenant_target_references(target_connection, plan, requested_tenant)
                preserved_before = _preserved_digests(
                    target_connection,
                    plan,
                    requested_tenant,
                    has_alembic_version="alembic_version" in actual_tables,
                )

                _set_constraints_deferrable(target_connection, target_fk_states)
                target_connection.exec_driver_sql("SET CONSTRAINTS ALL DEFERRED")
                _set_recovery_trigger_modes(target_connection, recovery_triggers, suspended=True)
                for table in _tenant_delete_order(plan):
                    target_connection.execute(
                        delete(table).where(tenant_row_scope(table, requested_tenant))
                    )
                target_connection.execute(
                    delete(plan.tenant_root).where(plan.tenant_root.c.id == requested_tenant)
                )
                target_connection.execute(
                    insert(plan.tenant_root),
                    [
                        dict(row)
                        for row in source_connection.execute(
                            select(plan.tenant_root).where(
                                plan.tenant_root.c.id == requested_tenant
                            )
                        ).mappings()
                    ],
                )
                copied_counts: dict[str, int] = {plan.tenant_root.name: 1}
                for table in plan.tenant_tables:
                    copied_counts[table.name] = _copy_table_rows(
                        source_connection, target_connection, table, requested_tenant
                    )
                target_connection.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")
                _restore_constraint_modes(target_connection, target_fk_states)
                _set_recovery_trigger_modes(target_connection, recovery_triggers, suspended=False)
                if _user_trigger_states(target_connection) != source_triggers:
                    raise TenantRecoveryError("trigger_modes_not_restored")
                _validate_supplemental_fks(target_connection, plan.metadata, target_signature[4])
                if _foreign_key_states(target_connection, expected_fk_count) != target_fk_states:
                    raise TenantRecoveryError("foreign_key_modes_not_restored")

                selected_after = _selected_digests(target_connection, plan, requested_tenant)
                if source_selected != selected_after:
                    raise TenantRecoveryError("requested_tenant_content_differs")
                preserved_after = _preserved_digests(
                    target_connection,
                    plan,
                    requested_tenant,
                    has_alembic_version="alembic_version" in actual_tables,
                )
                if preserved_before != preserved_after:
                    raise TenantRecoveryError("non_target_content_changed")

                validated_count = sum(1 for state in target_fk_states if state[4])
                return TenantRecoveryResult(
                    execution_id=token,
                    attempt=attempt,
                    copied_rows=tuple(sorted(copied_counts.items())),
                    selected_digests=selected_after,
                    preserved_digests=preserved_after,
                    validated_foreign_keys=validated_count,
                )
    except TenantRecoveryInventoryError as exc:
        raise TenantRecoveryError("model_inventory_changed") from exc
    finally:
        target_connection.close()
        source_connection.close()
