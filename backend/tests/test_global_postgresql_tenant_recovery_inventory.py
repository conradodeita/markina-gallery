from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, insert, select

from app.auth import Base
from app.global_postgresql_tenant_recovery_inventory import (
    GLOBAL_RELATIONS_REQUIRING_POLICY,
    SHARED_FK_TARGETS,
    TenantRecoveryInventoryError,
    inspect_tenant_recovery_model,
    tenant_row_scope,
)


def test_current_model_graph_is_fully_classified_but_shared_policy_stays_open() -> None:
    inventory = inspect_tenant_recovery_model(Base.metadata)

    assert len(inventory.tenant_scoped_tables) == 116
    assert {"media_archive_provider_binding", "media_archive_provider_credential_ref"} <= set(
        inventory.tenant_scoped_tables
    )
    assert inventory.tenant_root_table == "tenant"
    assert set(inventory.shared_fk_targets) == {
        "admin_user",
        "platform_owner",
        "photographer_credit_package",
    }
    assert set(inventory.global_relations_requiring_policy) == set(
        GLOBAL_RELATIONS_REQUIRING_POLICY
    )
    assert SHARED_FK_TARGETS == set(inventory.shared_fk_targets)
    assert "platform_tenant_signup_setting" in inventory.global_relations_requiring_policy
    with pytest.raises(TenantRecoveryInventoryError, match="relation_requires_shared_row_policy"):
        tenant_row_scope(Base.metadata.tables["platform_tenant_signup_setting"], uuid.uuid4())


def test_unrecognized_model_inventory_fails_closed() -> None:
    metadata = MetaData()
    Table("unexpected_global_relation", metadata, Column("id", Integer, primary_key=True))

    with pytest.raises(TenantRecoveryInventoryError, match="model_table_inventory_changed"):
        inspect_tenant_recovery_model(metadata)


def test_tenant_scope_selects_only_requested_rows_and_rejects_unclassified_table() -> None:
    metadata = MetaData()
    tenant = Table("tenant", metadata, Column("id", String, primary_key=True))
    scoped = Table(
        "tenant_record",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("tenant_id", String, nullable=False),
        Column("value", String, nullable=False),
    )
    global_table = Table(
        "global_setting",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("value", String, nullable=False),
    )
    engine = create_engine("sqlite:///:memory:")
    metadata.create_all(engine)
    target_tenant = str(uuid.uuid4())
    other_tenant = str(uuid.uuid4())
    with engine.begin() as connection:
        connection.execute(
            insert(tenant), [{"id": target_tenant}, {"id": other_tenant}]
        )
        connection.execute(
            insert(scoped),
            [
                {"id": 1, "tenant_id": target_tenant, "value": "target"},
                {"id": 2, "tenant_id": other_tenant, "value": "other"},
            ],
        )
        connection.execute(insert(global_table), {"id": 1, "value": "shared"})

    with engine.connect() as connection:
        selected_tenant = connection.execute(
            select(tenant).where(tenant_row_scope(tenant, target_tenant))
        ).mappings().all()
        selected_rows = connection.execute(
            select(scoped).where(tenant_row_scope(scoped, target_tenant))
        ).mappings().all()

    assert [row["id"] for row in selected_tenant] == [target_tenant]
    assert [row["value"] for row in selected_rows] == ["target"]
    with pytest.raises(
        TenantRecoveryInventoryError,
        match="relation_requires_shared_row_policy",
    ):
        tenant_row_scope(global_table, target_tenant)
