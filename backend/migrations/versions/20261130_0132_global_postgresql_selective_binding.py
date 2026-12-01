"""Vincula uma operação protegida de recuperação seletiva ao Tenant."""

import sqlalchemy as sa
from alembic import op

revision = "20261130_0132"
down_revision = "20261130_0131"
branch_labels = None
depends_on = None

TABLE = "global_postgresql_backup_operation"
COLS = ("selective_tenant_id", "selective_snapshot_id", "selective_workflow_sha")
CONSTRAINT = "ck_global_postgresql_backup_operation_selective_binding"


def upgrade() -> None:
    for name, kind in zip(COLS, (sa.Uuid(), sa.String(64), sa.String(40)), strict=True):
        op.add_column(TABLE, sa.Column(name, kind, nullable=True))
    op.create_check_constraint(
        CONSTRAINT,
        TABLE,
        "(selective_tenant_id IS NULL AND selective_snapshot_id IS NULL "
        "AND selective_workflow_sha IS NULL) OR "
        "(action = 'prepare_restore' AND selective_tenant_id IS NOT NULL "
        "AND selective_snapshot_id IS NOT NULL AND length(selective_snapshot_id) = 64 "
        "AND selective_workflow_sha IS NOT NULL AND length(selective_workflow_sha) = 40)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE NOWAIT")
    if connection.scalar(
        sa.text(f"SELECT EXISTS (SELECT 1 FROM {TABLE} WHERE selective_tenant_id IS NOT NULL)")
    ):
        raise RuntimeError("Preserve os vínculos de recuperação seletiva.")
    op.drop_constraint(CONSTRAINT, TABLE, type_="check")
    for name in reversed(COLS):
        op.drop_column(TABLE, name)
