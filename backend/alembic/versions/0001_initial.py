"""Initial schema for HTTT01 (docs/04_DATABASE_DESIGN.md).

Target: MySQL 8+ / PostgreSQL 16+. Also applies on SQLite for local dev/tests.
Created manually (autogenerate not reliable on SQLite); matches ORM models.
"""
from __future__ import annotations

import alembic.op as op
import sqlalchemy as sa


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _uq() -> sa.String:
    # UUIDs stored as String(36) for cross-DB portability.
    return sa.String(length=36)


def upgrade() -> None:
    uid = _uq

    # users
    op.create_table(
        "users",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="CUSTOMER"),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_id", "users", ["id"])

    # addresses
    op.create_table(
        "addresses",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("user_id", uid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_name", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("full_address", sa.Text(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_addresses_user_id", "addresses", ["user_id"])

    # categories
    op.create_table(
        "categories",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_categories_name", "categories", ["name"], unique=True)

    # products
    op.create_table(
        "products",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("category_id", uid(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("brand", sa.String(120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("gallery_urls", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_products_category_id", "products", ["category_id"])

    # product_variants
    op.create_table(
        "product_variants",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("product_id", uid(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(80), nullable=False),
        sa.Column("variant_name", sa.String(255), nullable=False),
        sa.Column("price_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("price_vnd >= 0", name="ck_variant_price_nonneg"),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])
    op.create_index("ix_product_variants_sku", "product_variants", ["sku"], unique=True)

    # spec_definitions
    op.create_table(
        "spec_definitions",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("category_id", uid(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column("is_filterable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("uq_specdef_category_code", "spec_definitions", ["category_id", "code"], unique=True)
    op.create_index("ix_specdef_category_id", "spec_definitions", ["category_id"])

    # spec_values
    op.create_table(
        "spec_values",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("definition_id", uid(), sa.ForeignKey("spec_definitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("value_text", sa.String(255), nullable=False),
    )
    op.create_index("uq_specvalue_variant_def", "spec_values", ["variant_id", "definition_id"], unique=True)
    op.create_index("ix_specvalue_variant_id", "spec_values", ["variant_id"])
    op.create_index("ix_specvalue_def_id", "spec_values", ["definition_id"])

    # carts
    op.create_table(
        "carts",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("user_id", uid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", name="uq_carts_user"),
    )

    # cart_items
    op.create_table(
        "cart_items",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("cart_id", uid(), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.CheckConstraint("quantity > 0", name="ck_cart_qty_pos"),
    )
    op.create_index("uq_cart_item_variant", "cart_items", ["cart_id", "variant_id"], unique=True)
    op.create_index("ix_cart_items_cart_id", "cart_items", ["cart_id"])

    # orders
    op.create_table(
        "orders",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("order_code", sa.String(32), nullable=False),
        sa.Column("customer_id", uid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="ONLINE"),
        sa.Column("fulfillment", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING_FULFILLMENT"),
        sa.Column("recipient_name_snapshot", sa.String(150), nullable=True),
        sa.Column("phone_snapshot", sa.String(20), nullable=True),
        sa.Column("address_snapshot", sa.Text(), nullable=True),
        sa.Column("subtotal_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("shipping_fee_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_amount_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("payment_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("created_by_staff_id", uid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_orders_customer_id", "orders", ["customer_id"])
    op.create_index("ix_orders_order_code", "orders", ["order_code"], unique=True)
    op.create_index("ix_orders_payment_deadline_at", "orders", ["payment_deadline_at"])
    op.create_index("ix_orders_pickup_deadline_at", "orders", ["pickup_deadline_at"])
    op.create_index("ix_orders_status", "orders", ["status"])

    # order_items
    op.create_table(
        "order_items",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("order_id", uid(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_snapshot_vnd", sa.BigInteger(), nullable=False),
        sa.Column("product_name_snapshot", sa.String(255), nullable=False),
        sa.Column("variant_name_snapshot", sa.String(255), nullable=False),
        sa.Column("sku_snapshot", sa.String(80), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_order_item_qty_pos"),
        sa.CheckConstraint("unit_price_snapshot_vnd >= 0", name="ck_order_item_price_nonneg"),
    )
    op.create_index("uq_order_item_variant", "order_items", ["order_id", "variant_id"], unique=True)
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index("ix_order_items_variant_id", "order_items", ["variant_id"])

    # payments
    op.create_table(
        "payments",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("order_id", uid(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("amount_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="UNPAID"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_note", sa.Text(), nullable=True),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("order_id", name="uq_payments_order"),
    )

    # payment_attempts
    op.create_table(
        "payment_attempts",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("payment_id", uid(), sa.ForeignKey("payments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False, server_default="VNPAY"),
        sa.Column("merchant_txn_ref", sa.String(100), nullable=False),
        sa.Column("provider_txn_id", sa.String(100), nullable=True),
        sa.Column("amount_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("response_code", sa.String(20), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_payment_attempts_merchant_ref", "payment_attempts", ["merchant_txn_ref"], unique=True)
    op.create_index("ix_payment_attempts_payment_id", "payment_attempts", ["payment_id"])

    # inventories
    op.create_table(
        "inventories",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("on_hand_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("on_hand_qty >= 0", name="ck_inv_onhand_nonneg"),
        sa.UniqueConstraint("variant_id", name="uq_inventories_variant"),
    )

    # stock_reservations
    op.create_table(
        "stock_reservations",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("order_item_id", uid(), sa.ForeignKey("order_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="HELD"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("quantity > 0", name="ck_reservation_qty_pos"),
        sa.UniqueConstraint("order_item_id", name="uq_stock_reservations_item"),
    )
    op.create_index("ix_stock_reservations_status", "stock_reservations", ["status"])

    # stock_receipts
    op.create_table(
        "stock_receipts",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("receipt_code", sa.String(32), nullable=False),
        sa.Column("staff_id", uid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="DRAFT"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by_id", uid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_stock_receipts_code", "stock_receipts", ["receipt_code"], unique=True)
    op.create_index("ix_stock_receipts_staff", "stock_receipts", ["staff_id"])

    # stock_receipt_items
    op.create_table(
        "stock_receipt_items",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("receipt_id", uid(), sa.ForeignKey("stock_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_receipt_qty_pos"),
    )
    op.create_index("uq_receipt_item_variant", "stock_receipt_items", ["receipt_id", "variant_id"], unique=True)
    op.create_index("ix_receipt_item_receipt", "stock_receipt_items", ["receipt_id"])

    # stock_adjustments
    op.create_table(
        "stock_adjustments",
        sa.Column("id", uid(), primary_key=True),
        sa.Column("variant_id", uid(), sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("admin_id", uid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("qty_before", sa.Integer(), nullable=True),
        sa.Column("qty_after", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_adj_delta_nonzero"),
    )
    op.create_index("ix_stock_adjustments_admin", "stock_adjustments", ["admin_id"])
    op.create_index("ix_stock_adjustments_variant", "stock_adjustments", ["variant_id"])

    # Partial unique: only one default address per user. Use dialect-aware
    # partial index for PostgreSQL and SQLite (MySQL does not support partial indexes;
    # single-default invariant is enforced in application service logic).
    dialect_name = op.get_bind().dialect.name
    if dialect_name == "postgresql":
        op.create_index(
            "uq_addresses_one_default",
            "addresses",
            ["user_id"],
            unique=True,
            postgresql_where=sa.text("is_default"),
        )
    elif dialect_name == "sqlite":
        op.execute(
            "CREATE UNIQUE INDEX uq_addresses_one_default "
            "ON addresses(user_id) WHERE is_default"
        )


def downgrade() -> None:
    for t in (
        "stock_adjustments",
        "stock_receipt_items",
        "stock_receipts",
        "stock_reservations",
        "inventories",
        "payment_attempts",
        "payments",
        "order_items",
        "orders",
        "cart_items",
        "carts",
        "spec_values",
        "spec_definitions",
        "product_variants",
        "products",
        "categories",
        "addresses",
        "users",
    ):
        op.drop_table(t)
