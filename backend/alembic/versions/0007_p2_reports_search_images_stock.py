"""P2.2-P2.8: daily_sales_summary, search_text + FULLTEXT, product_images, stock_movements, barcode, threshold."""
from __future__ import annotations

import uuid

import alembic.op as op
import sqlalchemy as sa

from app.domain.search import build_product_search_text


revision = "0007_p2_reports_search_images_stock"
down_revision = "0006_p2_indexes_inventory_version"
branch_labels = None
depends_on = None


def _backfill_product_search_text(bind: sa.Connection) -> None:
    cats = {
        row[0]: row[1]
        for row in bind.execute(sa.text("SELECT id, name FROM categories")).fetchall()
    }
    variants_by_prod: dict[str, list[tuple[str, str, str]]] = {}
    for vid, pid, sku, vname in bind.execute(
        sa.text("SELECT id, product_id, sku, variant_name FROM product_variants")
    ).fetchall():
        variants_by_prod.setdefault(pid, []).append((vid, sku, vname))

    specs_by_var: dict[str, list[str]] = {}
    for vid, val in bind.execute(
        sa.text("SELECT variant_id, value_text FROM spec_values")
    ).fetchall():
        if val:
            specs_by_var.setdefault(vid, []).append(str(val))

    for pid, cat_id, name, brand in bind.execute(
        sa.text("SELECT id, category_id, name, brand FROM products")
    ).fetchall():
        vlist = variants_by_prod.get(pid, [])
        attrs: list[str] = []
        for vid, _, _ in vlist:
            attrs.extend(specs_by_var.get(vid, []))
        st = build_product_search_text(
            name=name,
            brand=brand,
            category_name=cats.get(cat_id),
            variant_skus=[s for _, s, _ in vlist],
            variant_names=[n for _, _, n in vlist],
            variant_attributes=attrs,
        )
        bind.execute(
            sa.text("UPDATE products SET search_text = :st WHERE id = :pid"),
            {"st": st, "pid": pid},
        )


def _backfill_stock_movements(bind: sa.Connection) -> None:
    events: list[tuple[object, str, int, str, str, str, str | None]] = []

    for rec_id, confirmed_at, confirmed_by, staff_id in bind.execute(
        sa.text(
            "SELECT id, confirmed_at, confirmed_by_id, staff_id "
            "FROM stock_receipts WHERE status = 'CONFIRMED'"
        )
    ).fetchall():
        ts = confirmed_at
        actor = confirmed_by or staff_id
        for vid, qty in bind.execute(
            sa.text("SELECT variant_id, quantity FROM stock_receipt_items WHERE receipt_id = :rid"),
            {"rid": rec_id},
        ).fetchall():
            events.append((ts, vid, int(qty), "RECEIPT", "StockReceipt", rec_id, actor))

    for adj_id, vid, delta, admin_id, created_at in bind.execute(
        sa.text(
            "SELECT id, variant_id, quantity_delta, admin_id, created_at FROM stock_adjustments"
        )
    ).fetchall():
        events.append((created_at, vid, int(delta), "ADJUSTMENT", "StockAdjustment", adj_id, admin_id))

    for oid, source, status, completed_at, dispatched_at, created_at, staff_id in bind.execute(
        sa.text(
            "SELECT id, source, status, completed_at, dispatched_at, created_at, created_by_staff_id "
            "FROM orders WHERE status IN ('IN_DELIVERY', 'COMPLETED')"
        )
    ).fetchall():
        ts = dispatched_at or completed_at or created_at
        reason = "COUNTER_SALE" if source == "COUNTER" else "SALE"
        for vid, qty in bind.execute(
            sa.text("SELECT variant_id, quantity FROM order_items WHERE order_id = :oid"),
            {"oid": oid},
        ).fetchall():
            events.append((ts, vid, -int(qty), reason, "Order", oid, staff_id))

    events.sort(key=lambda e: (str(e[0] or ""), e[1], e[5]))
    running_by_variant: dict[str, int] = {}
    for ts, vid, delta, reason, ref_type, ref_id, actor in events:
        running = running_by_variant.get(vid, 0) + delta
        running_by_variant[vid] = running
        bind.execute(
            sa.text(
                "INSERT INTO stock_movements "
                "(id, variant_id, delta, reason, ref_type, ref_id, on_hand_after, actor_user_id, created_at) "
                "VALUES (:id, :vid, :delta, :reason, :ref_type, :ref_id, :after, :actor, COALESCE(:ts, CURRENT_TIMESTAMP))"
            ),
            {
                "id": str(uuid.uuid4()),
                "vid": vid,
                "delta": delta,
                "reason": reason,
                "ref_type": ref_type,
                "ref_id": ref_id,
                "after": running,
                "actor": actor,
                "ts": ts,
            },
        )


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    # P2.2: daily_sales_summary
    op.create_table(
        "daily_sales_summary",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("orders_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gross_revenue", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_daily_sales_date_source", "daily_sales_summary", ["date", "source"], unique=True
    )

    # P2.3: products.search_text + backfill + MySQL FULLTEXT ngram
    op.add_column("products", sa.Column("search_text", sa.Text(), nullable=True))
    _backfill_product_search_text(bind)
    if dialect_name == "mysql":
        op.execute("CREATE FULLTEXT INDEX ft_products_search_text ON products(search_text) WITH PARSER ngram")

    # P2.4: product_images
    op.create_table(
        "product_images",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "product_id",
            sa.String(length=36),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "variant_id",
            sa.String(length=36),
            sa.ForeignKey("product_variants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("alt", sa.String(length=255), nullable=True),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_product_images_product_id", "product_images", ["product_id"])
    op.create_index("ix_product_images_variant_id", "product_images", ["variant_id"])

    # P2.5: stock_movements + backfill + low_stock_threshold
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "variant_id",
            sa.String(length=36),
            sa.ForeignKey("product_variants.id"),
            nullable=False,
        ),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("ref_type", sa.String(length=32), nullable=True),
        sa.Column("ref_id", sa.String(length=64), nullable=True),
        sa.Column("on_hand_after", sa.Integer(), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_stock_movements_variant_created", "stock_movements", ["variant_id", "created_at"]
    )
    _backfill_stock_movements(bind)

    op.add_column(
        "product_variants",
        sa.Column("low_stock_threshold", sa.Integer(), nullable=True),
    )

    # P2.8: product_variants.barcode (nullable unique)
    op.add_column(
        "product_variants",
        sa.Column("barcode", sa.String(length=80), nullable=True),
    )
    op.create_index("ix_product_variants_barcode", "product_variants", ["barcode"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    with op.batch_alter_table("product_variants") as batch_op:
        batch_op.drop_index("ix_product_variants_barcode")
        batch_op.drop_column("barcode")
        batch_op.drop_column("low_stock_threshold")

    op.drop_index("ix_stock_movements_variant_created", table_name="stock_movements")
    op.drop_table("stock_movements")

    op.drop_index("ix_product_images_variant_id", table_name="product_images")
    op.drop_index("ix_product_images_product_id", table_name="product_images")
    op.drop_table("product_images")

    if dialect_name == "mysql":
        op.execute("DROP INDEX ft_products_search_text ON products")
    op.drop_column("products", "search_text")

    op.drop_index("uq_daily_sales_date_source", table_name="daily_sales_summary")
    op.drop_table("daily_sales_summary")
