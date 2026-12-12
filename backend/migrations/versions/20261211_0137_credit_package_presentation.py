"""Acrescenta textos e ícones opcionais ao catálogo de créditos."""

import sqlalchemy as sa
from alembic import op

revision = "20261211_0137"
down_revision = "20261209_0136"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "photographer_credit_package",
        sa.Column("benefits", sa.JSON(none_as_null=True), nullable=True),
    )
    op.add_column(
        "photographer_credit_package",
        sa.Column("badge_label", sa.String(48), nullable=True),
    )
    op.add_column(
        "photographer_credit_package",
        sa.Column("purchase_button_label", sa.String(40), nullable=True),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE photographer_credit_package IN ACCESS EXCLUSIVE MODE"))
    if connection.scalar(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM photographer_credit_package
            WHERE COALESCE(json_array_length(benefits), 0) > 0
               OR badge_label IS NOT NULL
               OR purchase_button_label IS NOT NULL
        )
    """)):
        raise RuntimeError("Downgrade removeria textos ou ícones do catálogo. Preserve o schema aditivo.")
    op.drop_column("photographer_credit_package", "purchase_button_label")
    op.drop_column("photographer_credit_package", "badge_label")
    op.drop_column("photographer_credit_package", "benefits")
