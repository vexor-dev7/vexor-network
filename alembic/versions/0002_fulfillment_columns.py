"""fulfillment columns: notifications.attempts, vpn_configurations.qr_encrypted, payments.receipt_kind

Idempotent on purpose: 0001 builds tables from the *current* models, so a fresh
database already has these columns, while a database created earlier does not.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _missing(table: str, column: str) -> bool:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    return column not in cols


def upgrade() -> None:
    if _missing("notifications", "attempts"):
        op.add_column("notifications", sa.Column("attempts", sa.Integer(), nullable=False,
                                                 server_default="0"))
    if _missing("vpn_configurations", "qr_encrypted"):
        op.add_column("vpn_configurations", sa.Column("qr_encrypted", sa.Text(), nullable=True))
    if _missing("payments", "receipt_kind"):
        op.add_column("payments", sa.Column("receipt_kind", sa.String(16), nullable=False,
                                            server_default="photo"))


def downgrade() -> None:
    pass  # additive change; nothing is dropped on purpose
