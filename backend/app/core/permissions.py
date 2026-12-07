"""Canonical RBAC permission codes and staff role definitions (F10)."""
from __future__ import annotations

from typing import Final

PERMISSION_DEFINITIONS: Final[list[tuple[str, str]]] = [
    ("orders.view", "Xem danh sách và chi tiết đơn hàng"),
    ("orders.receipt", "Xem và in hóa đơn đơn hàng"),
    ("orders.counter_sale", "Tạo đơn bán hàng tại quầy"),
    ("orders.dispatch", "Giao hàng và cập nhật vận đơn"),
    ("orders.fulfill", "Đánh dấu sẵn sàng, hoàn tất và hủy đơn nhận tại cửa hàng quá hạn"),
    ("catalog.staff_view", "Xem danh mục sản phẩm cho nhân viên"),
    ("variants.lookup", "Tra cứu nhanh biến thể theo SKU/barcode"),
    ("inventory.view", "Xem tồn kho"),
    ("inventory.low_stock", "Xem cảnh báo tồn kho thấp"),
    ("inventory.movements", "Xem lịch sử biến động kho"),
    ("inventory.receipts", "Tạo, sửa và xác nhận phiếu nhập kho"),
    ("inventory.adjust", "Điều chỉnh tồn kho và xem lịch sử điều chỉnh"),
    ("reports.view", "Xem và xuất báo cáo doanh thu, sản phẩm bán chạy, tồn kho"),
    ("payments.review", "Xem và xử lý thanh toán cần kiểm tra"),
]

ALL_PERMISSION_CODES: Final[tuple[str, ...]] = tuple(code for code, _ in PERMISSION_DEFINITIONS)

STAFF_ROLE_DEFINITIONS: Final[list[tuple[str, str, str, tuple[str, ...]]]] = [
    (
        "CASHIER",
        "Thu ngân",
        "Bán tại quầy, xem đơn hàng, in hóa đơn và tra cứu mã SKU/barcode",
        (
            "orders.view",
            "orders.receipt",
            "orders.counter_sale",
            "catalog.staff_view",
            "variants.lookup",
        ),
    ),
    (
        "WAREHOUSE",
        "Thủ kho",
        "Quản lý tồn kho, phiếu nhập, điều chỉnh kho, biến động kho, tồn thấp và giao vận",
        (
            "orders.view",
            "orders.dispatch",
            "catalog.staff_view",
            "inventory.view",
            "inventory.low_stock",
            "inventory.movements",
            "inventory.receipts",
            "inventory.adjust",
        ),
    ),
    (
        "MANAGER",
        "Quản lý cửa hàng",
        "Toàn bộ quyền nhân viên kèm báo cáo doanh thu và xử lý thanh toán cần kiểm tra",
        ALL_PERMISSION_CODES,
    ),
]

STAFF_ROLE_PERMISSIONS_MAP: Final[dict[str, frozenset[str]]] = {
    code: frozenset(perms) for code, _, _, perms in STAFF_ROLE_DEFINITIONS
}
