"""Vincula operações de restore ao run fixo despachado no GitHub Actions."""

import sqlalchemy as sa
from alembic import op

revision = "20261130_0130"
down_revision = "20261128_0129"
branch_labels = None
depends_on = None

_ERROR_CODES_BEFORE = (
    "'backup_disabled','daily_backup_already_completed','daily_backup_already_uncertain',"
    "'daily_backup_unavailable','isolated_target_unavailable','snapshot_unavailable',"
    "'configuration_invalid','tool_unavailable','tool_version_unverified','tool_version_mismatch',"
    "'database_configuration_invalid','database_credentials_permissions_unverified',"
    "'database_configuration_cleanup_failed','backup_execution_failed','pg_dump_failed',"
    "'snapshot_create_failed','snapshot_readback_failed','backup_receipt_invalid',"
    "'retention_receipt_invalid','retention_forget_unverified','retention_inventory_failed',"
    "'retention_inventory_invalid','retention_result_unverified','retention_scope_ambiguous',"
    "'retention_target_invalid','retention_target_not_latest','retention_target_unverified',"
    "'operation_failed','operation_interrupted'"
)
_DISPATCH_ERROR_CODES = (
    "'github_app_unavailable','github_app_auth_failed','github_dispatch_rejected',"
    "'github_dispatch_unknown'"
)


def upgrade() -> None:
    op.add_column(
        "global_postgresql_backup_operation",
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "global_postgresql_backup_operation",
        sa.Column("workflow_run_attempt", sa.SmallInteger(), nullable=True),
    )
    op.drop_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        f"error_code IS NULL OR error_code IN ({_ERROR_CODES_BEFORE},{_DISPATCH_ERROR_CODES})",
    )
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_workflow_link",
        "global_postgresql_backup_operation",
        "(workflow_run_id IS NULL AND workflow_run_attempt IS NULL) OR "
        "(action = 'prepare_restore' AND workflow_run_id > 0 AND workflow_run_attempt = 1)",
    )
    op.create_index(
        "uq_global_postgresql_backup_operation_workflow_run",
        "global_postgresql_backup_operation",
        ["workflow_run_id"],
        unique=True,
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Vínculo de workflow do backup global requer PostgreSQL.")
    connection.exec_driver_sql(
        "LOCK TABLE global_postgresql_backup_operation IN ACCESS EXCLUSIVE MODE NOWAIT"
    )
    if connection.scalar(sa.text(
        "SELECT EXISTS(SELECT 1 FROM global_postgresql_backup_operation "
        "WHERE workflow_run_id IS NOT NULL OR error_code IN "
        "('github_app_unavailable','github_app_auth_failed','github_dispatch_rejected',"
        "'github_dispatch_unknown'))"
    )):
        raise RuntimeError("Preserve vínculos e resultados de despacho de restore: rollback recusado.")

    op.drop_index(
        "uq_global_postgresql_backup_operation_workflow_run",
        table_name="global_postgresql_backup_operation",
    )
    op.drop_constraint(
        "ck_global_postgresql_backup_operation_workflow_link",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.drop_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.drop_column("global_postgresql_backup_operation", "workflow_run_attempt")
    op.drop_column("global_postgresql_backup_operation", "workflow_run_id")
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        f"error_code IS NULL OR error_code IN ({_ERROR_CODES_BEFORE})",
    )
