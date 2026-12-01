"""Persiste o handoff manual e auditado do backup PostgreSQL global."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_0129"
down_revision = "20261128_0128"
branch_labels = None
depends_on = None

_ACTIONS_BEFORE = (
    "'tenant.activate','tenant.suspend','console.access_denied','tenant.status_denied',"
    "'photographer.totp_revoked','photographer.totp_revoke_denied','tenant.host_ready',"
    "'tenant.host_activation_denied','media_archive.recovery_pricing_updated','tenant.reopened',"
    "'tenant.media_deletion_requested','tenant.media_deletion_retry','tenant.profile_reduced',"
    "'credit.granted','credit.revoked','credit.package_created','credit.package_updated',"
    "'credit.purchase_reviewed'"
)
_ERROR_CODES = (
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


def upgrade() -> None:
    op.create_table(
        "global_postgresql_backup_operation",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_admin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("previous_operation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("backup_run_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "action IN ('create_backup', 'verify_latest', 'prepare_restore')",
            name="ck_global_postgresql_backup_operation_action",
        ),
        sa.CheckConstraint(
            "status IN ('requested', 'running', 'validated', 'failed', 'unknown', 'unavailable')",
            name="ck_global_postgresql_backup_operation_status",
        ),
        sa.CheckConstraint(
            f"error_code IS NULL OR error_code IN ({_ERROR_CODES})",
            name="ck_global_postgresql_backup_operation_error_code",
        ),
        sa.CheckConstraint(
            "(status = 'requested' AND started_at IS NULL AND finished_at IS NULL AND error_code IS NULL) OR "
            "(status = 'running' AND started_at IS NOT NULL AND finished_at IS NULL AND error_code IS NULL) OR "
            "(status = 'validated' AND started_at IS NOT NULL AND finished_at IS NOT NULL "
            "AND backup_run_id IS NOT NULL AND error_code IS NULL) OR "
            "(status IN ('failed', 'unknown', 'unavailable') AND finished_at IS NOT NULL AND error_code IS NOT NULL)",
            name="ck_global_postgresql_backup_operation_state_shape",
        ),
        sa.ForeignKeyConstraint(
            ["actor_admin_id"], ["admin_user.id"], ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["previous_operation_id"], ["global_postgresql_backup_operation.id"], ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["backup_run_id"], ["global_postgresql_backup_run.id"], ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "actor_admin_id", "action", "idempotency_key",
            name="uq_global_postgresql_backup_operation_idempotency",
        ),
    )
    op.create_index(
        "ix_global_postgresql_backup_operation_status_created",
        "global_postgresql_backup_operation",
        ["status", "created_at"],
    )
    op.drop_constraint("ck_platform_admin_action", "platform_admin_event", type_="check")
    op.create_check_constraint(
        "ck_platform_admin_action",
        "platform_admin_event",
        f"action IN ({_ACTIONS_BEFORE},'global_backup.operation_requested')",
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Ledger de operações globais requer PostgreSQL.")
    connection.exec_driver_sql(
        "LOCK TABLE global_postgresql_backup_operation IN ACCESS EXCLUSIVE MODE NOWAIT"
    )
    connection.exec_driver_sql(
        "LOCK TABLE platform_admin_event IN SHARE ROW EXCLUSIVE MODE NOWAIT"
    )
    if connection.scalar(sa.text(
        "SELECT EXISTS(SELECT 1 FROM global_postgresql_backup_operation)"
    )) or connection.scalar(sa.text(
        "SELECT EXISTS(SELECT 1 FROM platform_admin_event "
        "WHERE action = 'global_backup.operation_requested')"
    )):
        raise RuntimeError("Preserve operações e auditorias de backup global: rollback recusado.")
    op.drop_constraint("ck_platform_admin_action", "platform_admin_event", type_="check")
    op.create_check_constraint(
        "ck_platform_admin_action", "platform_admin_event", f"action IN ({_ACTIONS_BEFORE})"
    )
    op.drop_index(
        "ix_global_postgresql_backup_operation_status_created",
        table_name="global_postgresql_backup_operation",
    )
    op.drop_table("global_postgresql_backup_operation")
