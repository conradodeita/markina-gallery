"""Adiciona o controle global inicialmente fechado e sua auditoria."""

import sqlalchemy as sa
from alembic import op

revision = "20261213_0138"
down_revision = "20261211_0137"
branch_labels = None
depends_on = None

_ACTIONS_BEFORE = (
    "'tenant.activate','tenant.suspend','console.access_denied','tenant.status_denied',"
    "'photographer.totp_revoked','photographer.totp_revoke_denied','tenant.host_ready',"
    "'tenant.host_activation_denied','media_archive.recovery_pricing_updated','tenant.reopened',"
    "'tenant.media_deletion_requested','tenant.media_deletion_retry','tenant.profile_reduced',"
    "'credit.granted','credit.revoked','credit.package_created','credit.package_updated',"
    "'credit.purchase_reviewed','global_backup.operation_requested'"
)
_TABLE = "platform_tenant_signup_setting"
_AUDIT_TABLE = "platform_admin_event"
_ACTION_CONSTRAINT = "ck_platform_admin_action"
_CONTEXT_CONSTRAINT = "ck_platform_admin_tenant_signup_context"


def upgrade() -> None:
    settings = op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_platform_tenant_signup_singleton"),
    )
    op.bulk_insert(settings, [{"id": 1, "enabled": False}])
    op.drop_constraint(_ACTION_CONSTRAINT, _AUDIT_TABLE, type_="check")
    op.create_check_constraint(
        _ACTION_CONSTRAINT, _AUDIT_TABLE, f"action IN ({_ACTIONS_BEFORE},'tenant_signup.updated')",
    )
    op.create_check_constraint(
        _CONTEXT_CONSTRAINT, _AUDIT_TABLE,
        "action != 'tenant_signup.updated' OR "
        "(result = 'success' AND tenant_id IS NULL AND object_id IS NULL "
        "AND previous_status IS NOT NULL AND next_status IS NOT NULL "
        "AND previous_status IN ('open','closed') AND next_status IN ('open','closed') "
        "AND previous_status <> next_status)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE platform_tenant_signup_setting, platform_admin_event IN ACCESS EXCLUSIVE MODE"))
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM platform_admin_event WHERE action = 'tenant_signup.updated')")):
        raise RuntimeError("A auditoria de cadastro deve ser preservada. Mantenha a expansão do schema.")
    op.drop_constraint(_CONTEXT_CONSTRAINT, _AUDIT_TABLE, type_="check")
    op.drop_constraint(_ACTION_CONSTRAINT, _AUDIT_TABLE, type_="check")
    op.create_check_constraint(_ACTION_CONSTRAINT, _AUDIT_TABLE, f"action IN ({_ACTIONS_BEFORE})")
    op.drop_table(_TABLE)
