"""Migration sintética do binding de provider do arquivo frio."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "20261201_0133_media_archive_provider_binding.py"
)
SPEC = importlib.util.spec_from_file_location("media_archive_provider_binding_migration", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)

TENANT_A = UUID("00000000-0000-4000-8000-000000000001")
TENANT_B = UUID("00000000-0000-4000-8000-000000000002")
CYCLE = UUID("00000000-0000-4000-8000-000000000011")
OBJECT = UUID("00000000-0000-4000-8000-000000000021")
PROVIDER_A = UUID("00000000-0000-4000-8000-000000000031")


def _legacy_catalog(engine: sa.Engine) -> None:
    metadata = sa.MetaData()
    tenant = sa.Table("tenant", metadata, sa.Column("id", sa.Uuid(), primary_key=True))
    cycle = sa.Table(
        "media_archive_cycle",
        metadata,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("parent_gallery_id", sa.Uuid(), nullable=False),
        sa.Column("folder_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_number", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.UniqueConstraint("id", "tenant_id", name="uq_media_archive_cycle_id_tenant"),
        sa.UniqueConstraint("folder_id", "cycle_number", name="uq_media_archive_cycle_folder_number"),
    )
    obj = sa.Table(
        "media_archive_object",
        metadata,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("source_ref", sa.String(255), nullable=False),
        sa.Column("object_type", sa.String(32), nullable=False),
        sa.Column("mime_type", sa.String(127), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["cycle_id", "tenant_id"],
            ["media_archive_cycle.id", "media_archive_cycle.tenant_id"],
            name="fk_media_archive_object_cycle_tenant",
        ),
        sa.UniqueConstraint("id", "tenant_id", name="uq_media_archive_object_id_tenant"),
        sa.UniqueConstraint("cycle_id", "source_ref", name="uq_media_archive_object_cycle_source"),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(tenant.insert(), [{"id": TENANT_A}, {"id": TENANT_B}])
        connection.execute(
            cycle.insert(),
            {
                "id": CYCLE,
                "tenant_id": TENANT_A,
                "parent_gallery_id": UUID("00000000-0000-4000-8000-000000000041"),
                "folder_id": UUID("00000000-0000-4000-8000-000000000051"),
                "cycle_number": 1,
            },
        )
        connection.execute(
            obj.insert(),
            {
                "id": OBJECT,
                "tenant_id": TENANT_A,
                "cycle_id": CYCLE,
                "source_ref": "synthetic:object-1",
                "object_type": "source",
                "mime_type": "image/jpeg",
                "size_bytes": 16,
                "sha256": "a" * 64,
            },
        )


def _run_migration(engine: sa.Engine, function) -> None:
    with engine.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            function()


def _binding_values(provider_id: UUID = PROVIDER_A) -> dict[str, object]:
    return {
        "id": provider_id,
        "tenant_id": TENANT_A,
        "provider_kind": "rclone_crypt",
        "provider_identity_fingerprint": "a" * 64,
        "fingerprint_key_version": 1,
        "destination_identity": "synthetic-local-root:tenant-a",
        "status": "active",
    }


def test_migration_adds_tenant_scoped_binding_without_rewriting_legacy_catalog(tmp_path: Path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'provider-binding.sqlite'}")
    _legacy_catalog(engine)

    _run_migration(engine, MIGRATION.upgrade)

    inspector = inspect(engine)
    assert {"media_archive_provider_binding", "media_archive_provider_credential_ref"} <= set(
        inspector.get_table_names()
    )
    assert "provider_id" in {column["name"] for column in inspector.get_columns("media_archive_cycle")}
    assert "provider_id" in {column["name"] for column in inspector.get_columns("media_archive_object")}
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT provider_id FROM media_archive_cycle WHERE id = :cycle"),
            {"cycle": CYCLE.hex},
        ).scalar_one() is None
        assert connection.execute(
            text("SELECT provider_id FROM media_archive_object WHERE id = :object"),
            {"object": OBJECT.hex},
        ).scalar_one() is None
        connection.execute(
            text(
                "INSERT INTO media_archive_provider_binding "
                "(id, tenant_id, provider_kind, provider_identity_fingerprint, "
                "fingerprint_key_version, destination_identity, status) "
                "VALUES (:id, :tenant, :kind, :fingerprint, 1, :destination, 'active')"
            ),
            {
                "id": PROVIDER_A.hex,
                "tenant": TENANT_A.hex,
                "kind": "rclone_crypt",
                "fingerprint": "a" * 64,
                "destination": "synthetic-local-root:tenant-a",
            },
        )
        connection.execute(
            text(
                "INSERT INTO media_archive_provider_credential_ref "
                "(id, tenant_id, provider_id, credential_version, secret_ref, status) "
                "VALUES (:id, :tenant, :provider, 1, :ref, 'current')"
            ),
            {
                "id": UUID("00000000-0000-4000-8000-000000000061").hex,
                "tenant": TENANT_A.hex,
                "provider": PROVIDER_A.hex,
                "ref": "synthetic-secret-ref://provider-a/v1",
            },
        )
        provider_b = UUID("00000000-0000-4000-8000-000000000032")
        connection.execute(
            text(
                "INSERT INTO media_archive_provider_binding "
                "(id, tenant_id, provider_kind, provider_identity_fingerprint, "
                "fingerprint_key_version, destination_identity, status) "
                "VALUES (:id, :tenant, 'rclone_crypt', :fingerprint, 1, :destination, 'active')"
            ),
            {
                "id": provider_b.hex,
                "tenant": TENANT_A.hex,
                "fingerprint": "b" * 64,
                "destination": "synthetic-local-root:tenant-a-other",
            },
        )

    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
        with connection.begin():
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text(
                        "INSERT INTO media_archive_provider_credential_ref "
                        "(id, tenant_id, provider_id, credential_version, secret_ref, status) "
                        "VALUES (:id, :tenant, :provider, 1, :ref, 'current')"
                    ),
                    {
                        "id": UUID("00000000-0000-4000-8000-000000000062").hex,
                        "tenant": TENANT_B.hex,
                        "provider": PROVIDER_A.hex,
                        "ref": "synthetic-secret-ref://wrong-tenant",
                    },
                )
            connection.execute(
                text("UPDATE media_archive_cycle SET provider_id = :provider WHERE id = :cycle"),
                {"provider": PROVIDER_A.hex, "cycle": CYCLE.hex},
            )
            connection.execute(
                text("UPDATE media_archive_object SET provider_id = :provider WHERE id = :object"),
                {"provider": PROVIDER_A.hex, "object": OBJECT.hex},
            )
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text("UPDATE media_archive_object SET provider_id = :provider WHERE id = :object"),
                    {"provider": provider_b.hex, "object": OBJECT.hex},
                )
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(
                    text(
                        "INSERT INTO media_archive_provider_credential_ref "
                        "(id, tenant_id, provider_id, credential_version, secret_ref, status) "
                        "VALUES (:id, :tenant, :provider, 2, :ref, 'current')"
                    ),
                    {
                        "id": UUID("00000000-0000-4000-8000-000000000063").hex,
                        "tenant": TENANT_A.hex,
                        "provider": PROVIDER_A.hex,
                        "ref": "synthetic-secret-ref://provider-a/v2",
                    },
                )

    engine.dispose()


def test_migration_refuses_downgrade_when_provider_identity_is_referenced(tmp_path: Path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'provider-binding-preserve.sqlite'}")
    _legacy_catalog(engine)
    _run_migration(engine, MIGRATION.upgrade)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO media_archive_provider_binding "
                "(id, tenant_id, provider_kind, provider_identity_fingerprint, "
                "fingerprint_key_version, destination_identity, status) "
                "VALUES (:id, :tenant, 'google_drive', :fingerprint, 1, :destination, 'active')"
            ),
            {
                "id": PROVIDER_A.hex,
                "tenant": TENANT_A.hex,
                "fingerprint": "b" * 64,
                "destination": "synthetic-drive-root:tenant-a",
            },
        )
        connection.execute(
            text("UPDATE media_archive_cycle SET provider_id = :provider WHERE id = :cycle"),
            {"provider": PROVIDER_A.hex, "cycle": CYCLE.hex},
        )

    with pytest.raises(RuntimeError, match="downgrade recusado"):
        _run_migration(engine, MIGRATION.downgrade)
    assert "provider_id" in {column["name"] for column in inspect(engine).get_columns("media_archive_cycle")}
    engine.dispose()


def test_migration_can_downgrade_only_when_binding_tables_are_empty(tmp_path: Path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'provider-binding-empty.sqlite'}")
    _legacy_catalog(engine)
    _run_migration(engine, MIGRATION.upgrade)

    _run_migration(engine, MIGRATION.downgrade)

    inspector = inspect(engine)
    assert "media_archive_provider_binding" not in inspector.get_table_names()
    assert "media_archive_provider_credential_ref" not in inspector.get_table_names()
    assert "provider_id" not in {column["name"] for column in inspector.get_columns("media_archive_cycle")}
    assert "provider_id" not in {column["name"] for column in inspector.get_columns("media_archive_object")}
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT source_ref FROM media_archive_object WHERE id = :object"),
            {"object": OBJECT.hex},
        ).scalar_one() == "synthetic:object-1"
    engine.dispose()
