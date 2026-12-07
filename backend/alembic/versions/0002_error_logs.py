"""Add error_logs table for file + database error logging."""
from __future__ import annotations

import alembic.op as op
import sqlalchemy as sa


revision = "0002_error_logs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "error_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("logger_name", sa.String(100), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("http_method", sa.String(10), nullable=True),
        sa.Column("request_path", sa.String(500), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("traceback", sa.Text(), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_error_logs_level", "error_logs", ["level"])
    op.create_index("ix_error_logs_error_code", "error_logs", ["error_code"])
    op.create_index("ix_error_logs_request_path", "error_logs", ["request_path"])
    op.create_index("ix_error_logs_status_code", "error_logs", ["status_code"])
    op.create_index("ix_error_logs_user_id", "error_logs", ["user_id"])
    op.create_index("ix_error_logs_created_at", "error_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("error_logs")
