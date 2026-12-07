"""Add request_id column to error_logs table."""
from __future__ import annotations

import alembic.op as op
import sqlalchemy as sa


revision = "0003_error_logs_request_id"
down_revision = "0002_error_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("error_logs", sa.Column("request_id", sa.String(length=64), nullable=True))
    op.create_index("ix_error_logs_request_id", "error_logs", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_error_logs_request_id", table_name="error_logs")
    op.drop_column("error_logs", "request_id")
