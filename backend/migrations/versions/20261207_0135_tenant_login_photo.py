"""Adiciona referência à foto da entrada de cada tenant."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_0135"
down_revision = "20261204_0134"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("branding_settings", sa.Column("login_photo_key", sa.String(length=512), nullable=True))


def downgrade() -> None:
    op.drop_column("branding_settings", "login_photo_key")
