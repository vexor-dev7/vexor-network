"""initial schema

Revision ID: 0001
Revises:
"""
from alembic import op
from app.db.base import Base
import app.db.models  # noqa: F401

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Initial baseline: created from the model metadata. Later migrations should be
    # generated with `alembic revision --autogenerate` and must be explicit.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
