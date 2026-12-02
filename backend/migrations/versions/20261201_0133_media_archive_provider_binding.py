"""Adiciona identidade durável de provider ao catálogo de arquivo frio."""

import sqlalchemy as sa
from alembic import op

revision = "20261201_0133"
down_revision = "20261130_0132"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media_archive_provider_binding",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("provider_kind", sa.String(length=32), nullable=False),
        sa.Column("provider_identity_fingerprint", sa.CHAR(length=64), nullable=False),
        sa.Column("fingerprint_key_version", sa.SmallInteger(), nullable=False),
        sa.Column("destination_identity", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "provider_kind IN ('google_drive', 'rclone_crypt')",
            name="ck_media_archive_provider_binding_kind",
        ),
        sa.CheckConstraint(
            "length(provider_identity_fingerprint) = 64",
            name="ck_media_archive_provider_binding_fingerprint_length",
        ),
        sa.CheckConstraint(
            "fingerprint_key_version >= 1",
            name="ck_media_archive_provider_binding_key_version",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'retired')",
            name="ck_media_archive_provider_binding_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND retired_at IS NULL) OR "
            "(status = 'retired' AND retired_at IS NOT NULL)",
            name="ck_media_archive_provider_binding_retired_at",
        ),
        sa.CheckConstraint(
            "length(destination_identity) BETWEEN 1 AND 512",
            name="ck_media_archive_provider_binding_destination",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "tenant_id", name="uq_media_archive_provider_binding_id_tenant",
        ),
        sa.UniqueConstraint(
            "tenant_id", "provider_kind", "fingerprint_key_version",
            "provider_identity_fingerprint", "destination_identity",
            name="uq_media_archive_provider_binding_identity",
        ),
    )
    op.create_table(
        "media_archive_provider_credential_ref",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("credential_version", sa.Integer(), nullable=False),
        sa.Column("secret_ref", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="current", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "credential_version > 0",
            name="ck_media_archive_provider_credential_ref_version",
        ),
        sa.CheckConstraint(
            "status IN ('current', 'retained', 'revoked')",
            name="ck_media_archive_provider_credential_ref_status",
        ),
        sa.CheckConstraint(
            "length(secret_ref) BETWEEN 1 AND 512",
            name="ck_media_archive_provider_credential_ref_secret_ref",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["provider_id", "tenant_id"],
            ["media_archive_provider_binding.id", "media_archive_provider_binding.tenant_id"],
            name="fk_media_archive_provider_credential_ref_binding",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "tenant_id", name="uq_media_archive_provider_credential_ref_id_tenant",
        ),
        sa.UniqueConstraint(
            "provider_id", "tenant_id", "credential_version",
            name="uq_media_archive_provider_credential_ref_version",
        ),
    )
    op.create_index(
        "uq_media_archive_provider_credential_ref_current",
        "media_archive_provider_credential_ref", ["tenant_id", "provider_id"],
        unique=True,
        sqlite_where=sa.text("status = 'current'"),
        postgresql_where=sa.text("status = 'current'"),
    )
    op.create_index(
        "ix_media_archive_provider_credential_ref_tenant_provider_status",
        "media_archive_provider_credential_ref", ["tenant_id", "provider_id", "status"],
    )

    with op.batch_alter_table("media_archive_cycle") as batch_op:
        batch_op.add_column(sa.Column("provider_id", sa.Uuid(), nullable=True))
        batch_op.create_unique_constraint(
            "uq_media_archive_cycle_id_tenant_provider", ["id", "tenant_id", "provider_id"],
        )
        batch_op.create_foreign_key(
            "fk_media_archive_cycle_provider_tenant",
            "media_archive_provider_binding", ["provider_id", "tenant_id"], ["id", "tenant_id"],
            ondelete="RESTRICT",
        )

    with op.batch_alter_table("media_archive_object") as batch_op:
        batch_op.add_column(sa.Column("provider_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_media_archive_object_provider_tenant",
            "media_archive_provider_binding", ["provider_id", "tenant_id"], ["id", "tenant_id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_media_archive_object_cycle_provider_tenant",
            "media_archive_cycle", ["cycle_id", "tenant_id", "provider_id"],
            ["id", "tenant_id", "provider_id"], ondelete="RESTRICT",
        )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "LOCK TABLE media_archive_provider_credential_ref, "
            "media_archive_provider_binding, media_archive_object, media_archive_cycle "
            "IN ACCESS EXCLUSIVE MODE NOWAIT"
        )
    elif connection.dialect.name != "sqlite":
        raise RuntimeError("Downgrade de bindings de arquivo frio não suportado neste banco.")
    binding_count = connection.scalar(
        sa.text("SELECT count(*) FROM media_archive_provider_binding")
    )
    credential_count = connection.scalar(
        sa.text("SELECT count(*) FROM media_archive_provider_credential_ref")
    )
    assigned_cycles = connection.scalar(
        sa.text("SELECT count(*) FROM media_archive_cycle WHERE provider_id IS NOT NULL")
    )
    assigned_objects = connection.scalar(
        sa.text("SELECT count(*) FROM media_archive_object WHERE provider_id IS NOT NULL")
    )
    if any((binding_count, credential_count, assigned_cycles, assigned_objects)):
        raise RuntimeError(
            "Preserve bindings e roteamento de mídia fria: downgrade recusado."
        )

    with op.batch_alter_table("media_archive_object") as batch_op:
        batch_op.drop_constraint(
            "fk_media_archive_object_cycle_provider_tenant", type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_media_archive_object_provider_tenant", type_="foreignkey",
        )
        batch_op.drop_column("provider_id")

    with op.batch_alter_table("media_archive_cycle") as batch_op:
        batch_op.drop_constraint(
            "fk_media_archive_cycle_provider_tenant", type_="foreignkey",
        )
        batch_op.drop_constraint(
            "uq_media_archive_cycle_id_tenant_provider", type_="unique",
        )
        batch_op.drop_column("provider_id")

    op.drop_index(
        "ix_media_archive_provider_credential_ref_tenant_provider_status",
        table_name="media_archive_provider_credential_ref",
    )
    op.drop_index(
        "uq_media_archive_provider_credential_ref_current",
        table_name="media_archive_provider_credential_ref",
    )
    op.drop_table("media_archive_provider_credential_ref")
    op.drop_table("media_archive_provider_binding")
