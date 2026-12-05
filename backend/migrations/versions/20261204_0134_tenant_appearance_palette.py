"""Armazena paleta de aparência controlada pelo tenant após a B1."""

import sqlalchemy as sa
from alembic import op

revision = "20261204_0134"
down_revision = "20261201_0133"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "branding_settings",
        sa.Column("appearance_palette", sa.String(length=24), server_default="neutral", nullable=False),
    )
    op.create_check_constraint(
        "ck_branding_appearance_palette",
        "branding_settings",
        "appearance_palette IN ('neutral','ruby','green','earth','blue','pink','sun','ocean','violet','amber')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_branding_appearance_palette", "branding_settings", type_="check")
    op.drop_column("branding_settings", "appearance_palette")
