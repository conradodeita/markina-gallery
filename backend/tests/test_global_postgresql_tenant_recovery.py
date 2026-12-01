from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    insert,
)
from sqlalchemy.exc import DBAPIError

from app.auth import Base
from app.global_postgresql_tenant_recovery import (
    TenantRecoveryError,
    _expected_database_name,
    _expected_marker,
    _foreign_key_states,
    _plan_from_metadata,
    _preserved_digests,
    _recover_tenant_on_isolated_target,
    _recovery_delete_triggers,
    _selected_digests,
    _tenant_delete_order,
    _validate_selected_row_closure,
)


def test_restrict_children_are_deleted_before_parents_and_cycles_fail_closed():
    from types import SimpleNamespace

    metadata = MetaData()
    parent = Table("a_parent", metadata, Column("id", Integer, primary_key=True))
    child = Table("z_child", metadata, Column("id", Integer, primary_key=True),
                  Column("parent_id", ForeignKey("a_parent.id", ondelete="RESTRICT")))
    plan = SimpleNamespace(tenant_tables=(parent, child))
    assert [table.name for table in _tenant_delete_order(plan)] == ["z_child", "a_parent"]
    parent.append_column(Column("child_id", ForeignKey("z_child.id", ondelete="RESTRICT")))
    with pytest.raises(TenantRecoveryError, match="restrict_foreign_key_cycle"):
        _tenant_delete_order(plan)


def test_isolated_restore_only_suspends_reviewed_tenant_history_triggers():
    from types import SimpleNamespace

    metadata = MetaData()
    history = Table("media_archive_event", metadata, Column("id", Integer, primary_key=True))
    plan = SimpleNamespace(tenant_tables=(history,))
    reviewed = ("media_archive_event", "media_archive_event_immutable", "O", True, "fixture-digest")
    global_trigger = ("photographer_terms_version", "photographer_terms_version_immutable", "O", True, "global-digest")
    assert _recovery_delete_triggers(plan, (reviewed, global_trigger)) == (reviewed,)
    unknown = ("media_archive_event", "unreviewed_history_guard", "O", True, "unknown-digest")
    with pytest.raises(TenantRecoveryError, match="unreviewed_delete_trigger"):
        _recovery_delete_triggers(plan, (unknown,))


def _tenant_cycle_metadata() -> MetaData:
    selected = {"derived_gallery", "parent_gallery", "photo_asset", "photo_folder"}
    closure = set(selected)
    while True:
        referenced = {
            next(iter(constraint.elements)).column.table.name
            for name in tuple(closure)
            for constraint in Base.metadata.tables[name].foreign_key_constraints
        }
        added = referenced - closure
        if not added:
            break
        closure.update(added)

    metadata = MetaData()
    for name in sorted(closure):
        Base.metadata.tables[name].to_metadata(metadata)
    Table(
        "synthetic_global_probe",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("value", String(80), nullable=False),
    )
    assert closure == {
        "client",
        "derived_gallery",
        "parent_gallery",
        "photo_asset",
        "photo_folder",
        "progressive_pricing_preset",
        "tenant",
    }
    return metadata


def _stable_id(namespace: uuid.UUID, value: str) -> uuid.UUID:
    return uuid.uuid5(namespace, value)


def _seed_gallery_cycle(engine, metadata: MetaData, tenant_ids: tuple[uuid.UUID, uuid.UUID], labels: tuple[str, str]) -> None:
    tenant = metadata.tables["tenant"]
    client = metadata.tables["client"]
    parent_gallery = metadata.tables["parent_gallery"]
    derived_gallery = metadata.tables["derived_gallery"]
    photo_folder = metadata.tables["photo_folder"]
    photo_asset = metadata.tables["photo_asset"]
    fixed_time = datetime(2026, 1, 1, tzinfo=timezone.utc)  # noqa: UP017
    with engine.begin() as connection:
        for index, (tenant_id, label) in enumerate(zip(tenant_ids, labels, strict=True)):
            client_id = _stable_id(tenant_id, "client")
            parent_id = _stable_id(tenant_id, "parent-gallery")
            derived_id = _stable_id(tenant_id, "derived-gallery")
            folder_id = _stable_id(tenant_id, "photo-folder")
            asset_id = _stable_id(tenant_id, "photo-asset")
            connection.execute(
                insert(tenant),
                {
                    "id": tenant_id,
                    "status": "active",
                    "photographer_name": f"synthetic-{label}",
                    "created_at": fixed_time,
                },
            )
            connection.execute(
                insert(client),
                {
                    "id": client_id,
                    "tenant_id": tenant_id,
                    "full_name": f"Synthetic {label}",
                    "phone_e164": f"+1555000000{index + 1}",
                },
            )
            connection.execute(
                insert(parent_gallery),
                {
                    "id": parent_id,
                    "tenant_id": tenant_id,
                    "name": f"Gallery {label}",
                    "cover_photo_id": None,
                    "created_at": fixed_time,
                },
            )
            connection.execute(
                insert(derived_gallery),
                {
                    "id": derived_id,
                    "tenant_id": tenant_id,
                    "parent_gallery_id": parent_id,
                    "client_id": client_id,
                    "name": f"Private {label}",
                    "created_at": fixed_time,
                },
            )
            connection.execute(
                insert(photo_folder),
                {
                    "id": folder_id,
                    "tenant_id": tenant_id,
                    "parent_gallery_id": parent_id,
                    "derived_gallery_id": derived_id,
                    "name": f"Folder {label}",
                    "created_at": fixed_time,
                    "updated_at": fixed_time,
                },
            )
            connection.execute(
                insert(photo_asset),
                {
                    "id": asset_id,
                    "tenant_id": tenant_id,
                    "parent_gallery_id": parent_id,
                    "derived_gallery_id": derived_id,
                    "folder_id": folder_id,
                    "filename": f"{label}.jpg",
                    "storage_key": f"synthetic/{label}.jpg",
                    "created_at": fixed_time,
                },
            )
            connection.execute(
                parent_gallery.update()
                .where(parent_gallery.c.id == parent_id)
                .values(cover_photo_id=asset_id)
            )
        connection.execute(
            insert(metadata.tables["synthetic_global_probe"]),
            {"id": 1, "value": "synthetic-global-stable"},
        )


def _make_shared_parent_plan() -> tuple[MetaData, object, object, object]:
    metadata = MetaData()
    tenant = Table("tenant", metadata, Column("id", String, primary_key=True))
    admin_user = Table(
        "admin_user",
        metadata,
        Column("id", String, primary_key=True),
        Column("display", String, nullable=False),
    )
    tenant_admin = Table(
        "tenant_admin",
        metadata,
        Column("id", String, primary_key=True),
        Column("tenant_id", String, ForeignKey("tenant.id"), nullable=False),
        Column("admin_user_id", String, ForeignKey("admin_user.id"), nullable=False),
    )
    return metadata, tenant, admin_user, tenant_admin


def test_shared_parent_must_exist_and_match_before_selective_recovery() -> None:
    metadata, tenant, admin_user, tenant_admin = _make_shared_parent_plan()
    plan = _plan_from_metadata(metadata, verify_model=False)
    source_engine = create_engine("sqlite:///:memory:")
    target_engine = create_engine("sqlite:///:memory:")
    metadata.create_all(source_engine)
    metadata.create_all(target_engine)
    for engine, display in ((source_engine, "same"), (target_engine, "same")):
        with engine.begin() as connection:
            connection.execute(insert(tenant), {"id": "tenant-a"})
            connection.execute(insert(admin_user), {"id": "owner-a", "display": display})
            connection.execute(
                insert(tenant_admin),
                {"id": "link-a", "tenant_id": "tenant-a", "admin_user_id": "owner-a"},
            )
    with source_engine.connect() as source, target_engine.connect() as target:
        _validate_selected_row_closure(source, target, plan, "tenant-a")
    with target_engine.begin() as connection:
        connection.execute(
            admin_user.update().where(admin_user.c.id == "owner-a").values(display="changed")
        )
    with (
        source_engine.connect() as source,
        target_engine.connect() as target,
        pytest.raises(
            TenantRecoveryError, match="shared_parent_differs_from_target"
        ),
    ):
        _validate_selected_row_closure(source, target, plan, "tenant-a")
    source_engine.dispose()
    target_engine.dispose()


def test_cross_tenant_direct_parent_reference_fails_closed() -> None:
    metadata = MetaData()
    tenant = Table("tenant", metadata, Column("id", String, primary_key=True))
    parent = Table(
        "tenant_parent",
        metadata,
        Column("id", String, primary_key=True),
        Column("tenant_id", String, ForeignKey("tenant.id"), nullable=False),
    )
    child = Table(
        "tenant_child",
        metadata,
        Column("id", String, primary_key=True),
        Column("tenant_id", String, ForeignKey("tenant.id"), nullable=False),
        Column("parent_id", String, ForeignKey("tenant_parent.id"), nullable=False),
    )
    plan = _plan_from_metadata(metadata, verify_model=False)
    source_engine = create_engine("sqlite:///:memory:")
    target_engine = create_engine("sqlite:///:memory:")
    metadata.create_all(source_engine)
    metadata.create_all(target_engine)
    with source_engine.begin() as connection:
        connection.execute(insert(tenant), [{"id": "tenant-a"}, {"id": "tenant-b"}])
        connection.execute(
            insert(parent), {"id": "parent-b", "tenant_id": "tenant-b"}
        )
        connection.execute(
            insert(child),
            {"id": "child-a", "tenant_id": "tenant-a", "parent_id": "parent-b"},
        )
    with (
        source_engine.connect() as source,
        target_engine.connect() as target,
        pytest.raises(
            TenantRecoveryError, match="source_cross_tenant_reference"
        ),
    ):
        _validate_selected_row_closure(source, target, plan, "tenant-a")
    source_engine.dispose()
    target_engine.dispose()


def test_postgresql_restores_one_tenant_across_fk_cycles_only() -> None:
    source_url = os.environ.get("PYP_TENANT_RECOVERY_SOURCE_DSN")
    target_url = os.environ.get("PYP_TENANT_RECOVERY_TARGET_DSN")
    execution_id = os.environ.get("PYP_TENANT_RECOVERY_EXECUTION_ID")
    if not source_url or not target_url or not execution_id:
        pytest.skip("isolated_local_postgresql_not_configured")

    from sqlalchemy import inspect as sa_inspect

    from app.global_postgresql_tenant_recovery import _execution_token

    token, attempt = _execution_token(execution_id, 1)
    source_marker = _expected_marker("source", token, attempt)
    target_marker = _expected_marker("target", token, attempt)
    source_engine = create_engine(
        source_url, connect_args={"application_name": source_marker}
    )
    target_engine = create_engine(
        target_url, connect_args={"application_name": target_marker}
    )
    metadata = _tenant_cycle_metadata()
    plan = _plan_from_metadata(metadata, verify_model=False)
    try:
        with source_engine.connect() as source:
            _verify_database_for_fixture(source, source_engine, "source", token, attempt)
            assert sa_inspect(source).get_table_names(schema="public") == []
        with target_engine.connect() as target:
            _verify_database_for_fixture(target, target_engine, "target", token, attempt)
            assert sa_inspect(target).get_table_names(schema="public") == []
        metadata.create_all(source_engine)
        metadata.create_all(target_engine)
        target_tenant = _stable_id(uuid.UUID(token), "tenant-target")
        other_tenant = _stable_id(uuid.UUID(token), "tenant-other")
        _seed_gallery_cycle(
            source_engine,
            metadata,
            (target_tenant, other_tenant),
            ("snapshot-target", "snapshot-other"),
        )
        _seed_gallery_cycle(
            target_engine,
            metadata,
            (target_tenant, other_tenant),
            ("current-target", "other-stable"),
        )

        expected_fk_count = sum(
            len(table.foreign_key_constraints) for table in metadata.tables.values()
        )
        with source_engine.connect() as source:
            source_fk_states = _foreign_key_states(source, expected_fk_count)
        with target_engine.connect() as target:
            target_fk_states_before = _foreign_key_states(target, expected_fk_count)
            preserved_before = _preserved_digests(
                target, plan, target_tenant, has_alembic_version=False
            )
        assert source_fk_states == target_fk_states_before

        result = _recover_tenant_on_isolated_target(
            source_engine,
            target_engine,
            tenant_id=target_tenant,
            execution_id=execution_id,
            attempt=attempt,
            plan=plan,
        )

        copied = dict(result.copied_rows)
        assert copied["tenant"] == 1
        assert copied["parent_gallery"] == 1
        assert copied["derived_gallery"] == 1
        assert copied["photo_folder"] == 1
        assert copied["photo_asset"] == 1
        assert result.validated_foreign_keys == expected_fk_count
        assert all(state[4] for state in target_fk_states_before)
        with target_engine.connect() as target:
            target_fk_states_after = _foreign_key_states(target, expected_fk_count)
            preserved_after = _preserved_digests(
                target, plan, target_tenant, has_alembic_version=False
            )
        assert target_fk_states_after == target_fk_states_before
        assert preserved_after == preserved_before == result.preserved_digests
        assert any(
            digest.table == "synthetic_global_probe" and digest.row_count == 1
            for digest in result.preserved_digests
        )
        assert any(
            digest.table == "photo_asset" and digest.scope.startswith("tenant:")
            for digest in result.preserved_digests
        )

        with target_engine.begin() as target:
            target.exec_driver_sql(
                """
                CREATE FUNCTION public.reject_tenant_recovery_probe()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'synthetic tenant-recovery rollback probe';
                END;
                $$
                """
            )
            target.exec_driver_sql(
                """
                CREATE TRIGGER reject_tenant_recovery_probe
                BEFORE INSERT ON public.tenant
                FOR EACH ROW EXECUTE FUNCTION public.reject_tenant_recovery_probe()
                """
            )
        with target_engine.connect() as target:
            selected_before_failure = _selected_digests(
                target, plan, other_tenant
            )
            preserved_before_failure = _preserved_digests(
                target, plan, other_tenant, has_alembic_version=False
            )
            fk_states_before_failure = _foreign_key_states(
                target, expected_fk_count
            )
        with pytest.raises(DBAPIError, match="synthetic tenant-recovery rollback probe"):
            _recover_tenant_on_isolated_target(
                source_engine,
                target_engine,
                tenant_id=other_tenant,
                execution_id=execution_id,
                attempt=attempt,
                plan=plan,
            )
        with target_engine.connect() as target:
            assert _selected_digests(target, plan, other_tenant) == selected_before_failure
            assert (
                _preserved_digests(
                    target, plan, other_tenant, has_alembic_version=False
                )
                == preserved_before_failure
            )
            assert (
                _foreign_key_states(target, expected_fk_count)
                == fk_states_before_failure
            )
    finally:
        source_engine.dispose()
        target_engine.dispose()


def _verify_database_for_fixture(connection, engine, kind, token, attempt) -> None:
    from app.global_postgresql_tenant_recovery import _verify_database_envelope

    assert engine.url.database == _expected_database_name(kind, token, attempt)
    _verify_database_envelope(
        connection, engine, kind=kind, token=token, attempt=attempt
    )
