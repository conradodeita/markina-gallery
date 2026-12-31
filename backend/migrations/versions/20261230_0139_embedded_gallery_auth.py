"""Adiciona a configuração opcional de autenticação incorporada."""

import sqlalchemy as sa
from alembic import op

revision = "20261230_0139"
down_revision = "20261213_0138"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("parent_gallery", sa.Column("embedded_auth_origin", sa.String(270), nullable=True))
    op.add_column("parent_gallery", sa.Column("embedded_auth_revision", sa.Uuid(), nullable=True))
    op.add_column("parent_gallery", sa.Column("embedded_auth_initial_capability_id", sa.Uuid(), nullable=True))
    op.create_index(
        "ix_parent_gallery_embedded_auth_revision", "parent_gallery", ["embedded_auth_revision"], unique=True,
    )
    op.add_column("auth_challenge", sa.Column("embedded_gallery_revision", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("auth_challenge", "embedded_gallery_revision")
    op.drop_index("ix_parent_gallery_embedded_auth_revision", table_name="parent_gallery")
    op.drop_column("parent_gallery", "embedded_auth_initial_capability_id")
    op.drop_column("parent_gallery", "embedded_auth_revision")
    op.drop_column("parent_gallery", "embedded_auth_origin")
