"""P3: shipping_rules, shipment tracking on orders, RBAC permissions/roles, product slugs."""
from __future__ import annotations

import uuid

import alembic.op as op
import sqlalchemy as sa

from app.domain.search import slugify_product_name

revision = "0008_p3_shipping_rbac_slugs"
down_revision = "0007_p2_reports_search_images_stock"
branch_labels = None
depends_on = None


# Frozen P3 seed data so later role changes use their own migration.
PERMISSIONS = (('orders.view', 'Xem danh sách và chi tiết đơn hàng'),
 ('orders.receipt', 'Xem và in hóa đơn đơn hàng'),
 ('orders.counter_sale', 'Tạo đơn bán hàng tại quầy'),
 ('orders.dispatch', 'Giao hàng và cập nhật vận đơn'),
 ('orders.fulfill', 'Đánh dấu sẵn sàng, hoàn tất và hủy đơn nhận tại cửa hàng quá hạn'),
 ('catalog.staff_view', 'Xem danh mục sản phẩm cho nhân viên'),
 ('variants.lookup', 'Tra cứu nhanh biến thể theo SKU/barcode'),
 ('inventory.view', 'Xem tồn kho'),
 ('inventory.low_stock', 'Xem cảnh báo tồn kho thấp'),
 ('inventory.movements', 'Xem lịch sử biến động kho'),
 ('inventory.receipts', 'Tạo, sửa và xác nhận phiếu nhập kho'),
 ('inventory.adjust', 'Điều chỉnh tồn kho và xem lịch sử điều chỉnh'),
 ('reports.view', 'Xem và xuất báo cáo doanh thu, sản phẩm bán chạy, tồn kho'),
 ('payments.review', 'Xem và xử lý thanh toán cần kiểm tra'))

STAFF_ROLES = (('CASHIER',
  'Thu ngân',
  'Bán tại quầy, xem đơn hàng, in hóa đơn và tra cứu mã SKU/barcode',
  ('orders.view', 'orders.receipt', 'orders.counter_sale', 'catalog.staff_view', 'variants.lookup')),
 ('WAREHOUSE',
  'Thủ kho',
  'Quản lý tồn kho, phiếu nhập, điều chỉnh kho, biến động kho, tồn thấp và giao vận',
  ('orders.view',
   'orders.dispatch',
   'catalog.staff_view',
   'inventory.view',
   'inventory.low_stock',
   'inventory.movements',
   'inventory.receipts',
   'inventory.adjust')),
 ('MANAGER',
  'Quản lý cửa hàng',
  'Toàn bộ quyền nhân viên kèm báo cáo doanh thu và xử lý thanh toán cần kiểm tra',
  ('orders.view',
   'orders.receipt',
   'orders.counter_sale',
   'orders.dispatch',
   'orders.fulfill',
   'catalog.staff_view',
   'variants.lookup',
   'inventory.view',
   'inventory.low_stock',
   'inventory.movements',
   'inventory.receipts',
   'inventory.adjust',
   'reports.view',
   'payments.review')))

def _seed_rbac(bind: sa.Connection) -> None:
    for code, desc in PERMISSIONS:
        exists = bind.execute(
            sa.text("SELECT 1 FROM permissions WHERE code = :code"),
            {"code": code},
        ).fetchone()
        if exists is None:
            bind.execute(
                sa.text("INSERT INTO permissions (code, description) VALUES (:code, :desc)"),
                {"code": code, "desc": desc},
            )
        else:
            bind.execute(
                sa.text("UPDATE permissions SET description = :desc WHERE code = :code"),
                {"code": code, "desc": desc},
            )

    for role_code, role_name, role_desc, perm_codes in STAFF_ROLES:
        row = bind.execute(
            sa.text("SELECT id FROM staff_roles WHERE code = :code"),
            {"code": role_code},
        ).fetchone()
        if row is None:
            role_id = str(uuid.uuid4())
            bind.execute(
                sa.text(
                    "INSERT INTO staff_roles (id, code, name, description, created_at) "
                    "VALUES (:id, :code, :name, :desc, CURRENT_TIMESTAMP)"
                ),
                {"id": role_id, "code": role_code, "name": role_name, "desc": role_desc},
            )
        else:
            role_id = str(row[0])

        for pcode in perm_codes:
            link = bind.execute(
                sa.text(
                    "SELECT 1 FROM staff_role_permissions "
                    "WHERE staff_role_id = :rid AND permission_code = :pcode"
                ),
                {"rid": role_id, "pcode": pcode},
            ).fetchone()
            if link is None:
                bind.execute(
                    sa.text(
                        "INSERT INTO staff_role_permissions (staff_role_id, permission_code) "
                        "VALUES (:rid, :pcode)"
                    ),
                    {"rid": role_id, "pcode": pcode},
                )


def _backfill_product_slugs(bind: sa.Connection) -> None:
    rows = bind.execute(sa.text("SELECT id, name, slug FROM products ORDER BY created_at ASC, id ASC")).fetchall()
    used: set[str] = {str(r[2]) for r in rows if r[2]}
    for pid, name, existing_slug in rows:
        if existing_slug:
            continue
        base = slugify_product_name(name)
        candidate = base[:260]
        suffix = 2
        while candidate in used:
            suffix_str = f"-{suffix}"
            candidate = f"{base[: 260 - len(suffix_str)]}{suffix_str}"
            suffix += 1
        used.add(candidate)
        bind.execute(
            sa.text("UPDATE products SET slug = :slug WHERE id = :pid"),
            {"slug": candidate, "pid": pid},
        )


def upgrade() -> None:
    bind = op.get_bind()

    # P3.1: shipping_rules table
    op.create_table(
        "shipping_rules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("province_code", sa.String(length=32), nullable=True),
        sa.Column("base_fee_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("free_threshold_vnd", sa.BigInteger(), nullable=True),
        sa.Column("per_item_fee_vnd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("base_fee_vnd >= 0", name="ck_shipping_base_fee_nonneg"),
        sa.CheckConstraint("per_item_fee_vnd >= 0", name="ck_shipping_per_item_nonneg"),
    )
    op.create_index("ix_shipping_rules_province_code", "shipping_rules", ["province_code"])
    op.create_index(
        "ix_shipping_rules_active_province_priority",
        "shipping_rules",
        ["active", "province_code", "priority"],
    )

    # P3.1: addresses.province_code + orders shipment columns
    op.add_column("addresses", sa.Column("province_code", sa.String(length=32), nullable=True))
    op.add_column("orders", sa.Column("carrier", sa.String(length=64), nullable=True))
    op.add_column("orders", sa.Column("tracking_code", sa.String(length=128), nullable=True))
    op.add_column("orders", sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True))

    # P3.3: products.slug + backfill
    op.add_column("products", sa.Column("slug", sa.String(length=280), nullable=True))
    _backfill_product_slugs(bind)
    op.create_index("ix_products_slug", "products", ["slug"], unique=True)

    # P3.2: permissions, staff_roles, staff_role_permissions, users.staff_role_id
    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=64), primary_key=True),
        sa.Column("description", sa.String(length=255), nullable=False),
    )
    op.create_table(
        "staff_roles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_staff_roles_code", "staff_roles", ["code"], unique=True)
    op.create_table(
        "staff_role_permissions",
        sa.Column(
            "staff_role_id",
            sa.String(length=36),
            sa.ForeignKey("staff_roles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "permission_code",
            sa.String(length=64),
            sa.ForeignKey("permissions.code", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("staff_role_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_users_staff_role_id",
            "staff_roles",
            ["staff_role_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_users_staff_role_id", ["staff_role_id"])

    _seed_rbac(bind)


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_staff_role_id")
        batch_op.drop_constraint("fk_users_staff_role_id", type_="foreignkey")
        batch_op.drop_column("staff_role_id")

    op.drop_table("staff_role_permissions")
    op.drop_index("ix_staff_roles_code", table_name="staff_roles")
    op.drop_table("staff_roles")
    op.drop_table("permissions")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_index("ix_products_slug")
        batch_op.drop_column("slug")

    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_column("shipped_at")
        batch_op.drop_column("tracking_code")
        batch_op.drop_column("carrier")

    with op.batch_alter_table("addresses") as batch_op:
        batch_op.drop_column("province_code")

    op.drop_index("ix_shipping_rules_active_province_priority", table_name="shipping_rules")
    op.drop_index("ix_shipping_rules_province_code", table_name="shipping_rules")
    op.drop_table("shipping_rules")
