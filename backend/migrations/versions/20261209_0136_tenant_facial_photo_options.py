"""Preferências dos caminhos de referência facial; preserva buscas e índices."""

import sqlalchemy as sa
from alembic import op

revision = "20261209_0136"
down_revision = "20261207_0135"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant", sa.Column("facial_library_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("tenant", sa.Column("facial_camera_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    # Não permitir perda silenciosa de preferências já configuradas.
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE tenant IN ACCESS EXCLUSIVE MODE"))
    if connection.scalar(sa.text("SELECT count(*) FROM tenant WHERE NOT facial_library_enabled OR NOT facial_camera_enabled")):
        raise RuntimeError("Downgrade removeria preferências; preserve a expansão de schema.")
    op.drop_column("tenant", "facial_camera_enabled")
    op.drop_column("tenant", "facial_library_enabled")
