"""Persiste o recibo allowlisted do callback OIDC de restore isolado."""

import sqlalchemy as sa
from alembic import op

revision = "20261130_0131"
down_revision = "20261130_0130"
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
    "'operation_failed','operation_interrupted','github_app_unavailable','github_app_auth_failed',"
    "'github_dispatch_rejected','github_dispatch_unknown'"
)
_CALLBACK_ERROR_CODES = (
    "'restore_callback_conflict','restore_callback_receipt_invalid','restore_cleanup_unverified',"
    "'restore_execution_failed','restore_result_unknown','restore_snapshot_not_latest'"
)


def upgrade() -> None:
    op.add_column(
        "global_postgresql_backup_operation",
        sa.Column("restore_receipt_json", sa.Text(), nullable=True),
    )
    op.add_column(
        "global_postgresql_backup_operation",
        sa.Column("restore_receipt_sha256", sa.String(length=64), nullable=True),
    )
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_restore_receipt_pair",
        "global_postgresql_backup_operation",
        "(restore_receipt_json IS NULL AND restore_receipt_sha256 IS NULL) OR "
        "(action = 'prepare_restore' AND restore_receipt_json IS NOT NULL "
        "AND restore_receipt_sha256 IS NOT NULL AND length(restore_receipt_sha256) = 64 "
        "AND lower(restore_receipt_sha256) = restore_receipt_sha256)",
    )
    op.drop_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        f"error_code IS NULL OR error_code IN ({_ERROR_CODES_BEFORE},{_CALLBACK_ERROR_CODES})",
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Recibos de callback global requerem PostgreSQL.")
    connection.exec_driver_sql(
        "LOCK TABLE global_postgresql_backup_operation IN ACCESS EXCLUSIVE MODE NOWAIT"
    )
    if connection.scalar(sa.text(
        "SELECT EXISTS(SELECT 1 FROM global_postgresql_backup_operation "
        "WHERE restore_receipt_json IS NOT NULL OR restore_receipt_sha256 IS NOT NULL "
        "OR error_code IN ('restore_callback_conflict','restore_callback_receipt_invalid',"
        "'restore_cleanup_unverified','restore_execution_failed','restore_result_unknown',"
        "'restore_snapshot_not_latest'))"
    )):
        raise RuntimeError("Preserve recibos e resultados de restore: rollback recusado.")

    op.drop_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.create_check_constraint(
        "ck_global_postgresql_backup_operation_error_code",
        "global_postgresql_backup_operation",
        f"error_code IS NULL OR error_code IN ({_ERROR_CODES_BEFORE})",
    )
    op.drop_constraint(
        "ck_global_postgresql_backup_operation_restore_receipt_pair",
        "global_postgresql_backup_operation",
        type_="check",
    )
    op.drop_column("global_postgresql_backup_operation", "restore_receipt_sha256")
    op.drop_column("global_postgresql_backup_operation", "restore_receipt_json")
