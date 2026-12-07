"""P2.1: hot-query indexes, inventories.held_qty materialization, optimistic lock versions."""
from __future__ import annotations

import alembic.op as op
import sqlalchemy as sa


revision = "0006_p2_indexes_inventory_version"
down_revision = "0005_p1_auth_idempotency_outbox"
branch_labels = None
depends_on = None


def _existing_index_info(table_name: str) -> tuple[set[str], set[tuple[str, ...]]]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    names: set[str] = set()
    col_tuples: set[tuple[str, ...]] = set()
    for idx in inspector.get_indexes(table_name):
        if idx.get("name"):
            names.add(str(idx["name"]))
        cols = tuple(idx.get("column_names") or ())
        if cols:
            col_tuples.add(cols)
    return names, col_tuples


def _create_index_if_missing(name: str, table_name: str, columns: list[str]) -> None:
    names, col_tuples = _existing_index_info(table_name)
    if name in names or tuple(columns) in col_tuples:
        return
    op.create_index(name, table_name, columns)


def _drop_index_if_exists(name: str, table_name: str) -> None:
    names, _ = _existing_index_info(table_name)
    if name in names:
        op.drop_index(name, table_name=table_name)


def upgrade() -> None:
    # Add variant_id on stock_reservations so (variant_id, status) can be indexed directly.
    with op.batch_alter_table("stock_reservations") as batch_op:
        batch_op.add_column(sa.Column("variant_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_stock_reservations_variant_id",
            "product_variants",
            ["variant_id"],
            ["id"],
        )

    op.execute(
        sa.text(
            "UPDATE stock_reservations SET variant_id = ("
            "SELECT order_items.variant_id FROM order_items "
            "WHERE order_items.id = stock_reservations.order_item_id)"
        )
    )

    _create_index_if_missing("ix_orders_status_created_at", "orders", ["status", "created_at"])
    _create_index_if_missing("ix_orders_source_completed_at", "orders", ["source", "completed_at"])
    _create_index_if_missing(
        "ix_orders_status_payment_deadline", "orders", ["status", "payment_deadline_at"]
    )
    _create_index_if_missing(
        "ix_orders_status_pickup_deadline", "orders", ["status", "pickup_deadline_at"]
    )
    _create_index_if_missing("ix_stock_reservations_status", "stock_reservations", ["status"])
    _create_index_if_missing(
        "ix_stock_reservations_variant_status", "stock_reservations", ["variant_id", "status"]
    )
    _create_index_if_missing("ix_payment_attempts_status", "payment_attempts", ["status"])
    _create_index_if_missing(
        "ix_audit_events_entity_type_id", "audit_events", ["entity_type", "entity_id"]
    )
    _create_index_if_missing("ix_audit_events_created_at", "audit_events", ["created_at"])
    _create_index_if_missing(
        "ix_outbox_messages_status_next_attempt",
        "outbox_messages",
        ["status", "next_attempt_at"],
    )

    # inventories.held_qty backfilled from sum of HELD stock_reservations
    op.add_column(
        "inventories",
        sa.Column("held_qty", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        sa.text(
            "UPDATE inventories SET held_qty = COALESCE(("
            "SELECT SUM(sr.quantity) FROM stock_reservations sr "
            "JOIN order_items oi ON oi.id = sr.order_item_id "
            "WHERE oi.variant_id = inventories.variant_id AND sr.status = 'HELD'"
            "), 0)"
        )
    )

    # Optimistic lock version columns
    op.add_column(
        "products",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "product_variants",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    op.drop_column("product_variants", "version")
    op.drop_column("products", "version")
    op.drop_column("inventories", "held_qty")

    _drop_index_if_exists("ix_outbox_messages_status_next_attempt", "outbox_messages")
    _drop_index_if_exists("ix_audit_events_entity_type_id", "audit_events")
    _drop_index_if_exists("ix_payment_attempts_status", "payment_attempts")
    _drop_index_if_exists("ix_stock_reservations_variant_status", "stock_reservations")
    _drop_index_if_exists("ix_orders_status_pickup_deadline", "orders")
    _drop_index_if_exists("ix_orders_status_payment_deadline", "orders")
    _drop_index_if_exists("ix_orders_source_completed_at", "orders")
    _drop_index_if_exists("ix_orders_status_created_at", "orders")

    with op.batch_alter_table("stock_reservations") as batch_op:
        batch_op.drop_constraint("fk_stock_reservations_variant_id", type_="foreignkey")
        batch_op.drop_column("variant_id")
