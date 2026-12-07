"""Inventory, stock receipt, admin stock adjustment, and report service (docs/05 §7, 07 §7)."""
from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
import io
import logging
from typing import Any, List, Optional

from app.core.config import get_settings
from app.core.enums import ReceiptStatus, StockMovementReason
from app.core.errors import business_error
from app.core.time import utcnow
from app.domain import receipt_code
from app.domain.stock import assert_adjustment_valid, assert_held_invariant, available_for
from app.models import StockAdjustment, StockMovement, StockReceipt, StockReceiptItem, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit
from app.services.outbox_service import enqueue_low_stock_alert_if_needed

logger = logging.getLogger("httt01.inventory")


def _aggregate_receipt_items(uow: UnitOfWorkProtocol, items: List[dict]) -> list[tuple[str, int]]:
    """Aggregate quantities by variant_id and verify every variant exists."""
    qty_by_variant: dict[str, int] = {}
    for item in items:
        vid = item["variant_id"]
        qty_by_variant[vid] = qty_by_variant.get(vid, 0) + item["quantity"]
    variants = uow.variants.get_by_ids(list(qty_by_variant.keys()))
    for vid in qty_by_variant:
        if vid not in variants:
            raise business_error("NOT_FOUND", "Biến thể không tồn tại", 404)
    return list(qty_by_variant.items())


def _build_receipt_dict(receipt: StockReceipt, items: list[StockReceiptItem]) -> dict:
    return {
        "id": receipt.id,
        "receipt_code": receipt.receipt_code,
        "status": receipt.status,
        "staff_id": receipt.staff_id,
        "items": [{"variant_id": i.variant_id, "quantity": i.quantity} for i in items],
        "confirmed_at": receipt.confirmed_at,
    }


def create_receipt(uow: UnitOfWorkProtocol, staff: User, items: List[dict]) -> dict:
    aggregated = _aggregate_receipt_items(uow, items)
    receipt = StockReceipt(
        receipt_code=receipt_code(),
        staff_id=staff.id,
        status=ReceiptStatus.DRAFT.value,
    )
    uow.receipts.add(receipt)
    uow.flush()
    uow.receipts.replace_items(receipt.id, aggregated)
    uow.commit()
    saved_items = list(uow.receipts.list_items(receipt.id))
    return _build_receipt_dict(receipt, saved_items)


def get_receipt(uow: UnitOfWorkProtocol, receipt_id: str) -> dict:
    receipt = uow.receipts.get_by_id(receipt_id)
    if receipt is None:
        raise business_error("NOT_FOUND", "Không tìm thấy phiếu nhập", 404)
    items = list(uow.receipts.list_items(receipt.id))
    return _build_receipt_dict(receipt, items)


def replace_draft_receipt(uow: UnitOfWorkProtocol, staff: User, receipt_id: str, items: List[dict]) -> dict:
    receipt = uow.receipts.get_with_lock(receipt_id)
    if receipt is None:
        raise business_error("NOT_FOUND", "Không tìm thấy phiếu nhập", 404)
    if receipt.status != ReceiptStatus.DRAFT.value:
        raise business_error("RECEIPT_ALREADY_CONFIRMED", "Phiếu đã xác nhận, không sửa được", 409)
    aggregated = _aggregate_receipt_items(uow, items)
    uow.receipts.replace_items(receipt.id, aggregated)
    uow.commit()
    saved_items = list(uow.receipts.list_items(receipt.id))
    return _build_receipt_dict(receipt, saved_items)


def delete_draft_receipt(uow: UnitOfWorkProtocol, staff: User, receipt_id: str) -> None:
    receipt = uow.receipts.get_with_lock(receipt_id)
    if receipt is None:
        raise business_error("NOT_FOUND", "Không tìm thấy phiếu nhập", 404)
    if receipt.status != ReceiptStatus.DRAFT.value:
        raise business_error(
            "RECEIPT_ALREADY_CONFIRMED",
            "Phiếu đã xác nhận không thể xóa",
            409,
        )
    items = list(uow.receipts.list_items(receipt.id))
    receipt_code = receipt.receipt_code
    uow.receipts.delete(receipt)
    audit(
        uow,
        staff,
        "RECEIPT_DELETE",
        ("StockReceipt", receipt_id),
        {"receipt_code": receipt_code, "items_count": len(items)},
        None,
    )
    uow.commit()


def confirm_receipt(uow: UnitOfWorkProtocol, staff: User, receipt_id: str) -> dict:
    receipt = uow.receipts.get_with_lock(receipt_id)
    if receipt is None:
        raise business_error("NOT_FOUND", "Không tìm thấy phiếu nhập", 404)
    if receipt.status != ReceiptStatus.DRAFT.value:
        raise business_error("RECEIPT_ALREADY_CONFIRMED", "Phiếu đã được xác nhận trước đó", 409)

    receipt_items = list(uow.receipts.list_items(receipt.id))
    qty_by_variant: dict[str, int] = {}
    for ri in receipt_items:
        qty_by_variant[ri.variant_id] = qty_by_variant.get(ri.variant_id, 0) + ri.quantity

    invs = uow.inventories.lock_by_variants(list(qty_by_variant.keys()))
    for vid, qty in qty_by_variant.items():
        invs[vid].on_hand_qty += qty
        uow.stock_movements.add(
            StockMovement(
                variant_id=vid,
                delta=qty,
                reason=StockMovementReason.RECEIPT.value,
                ref_type="StockReceipt",
                ref_id=receipt.id,
                on_hand_after=invs[vid].on_hand_qty,
                actor_user_id=staff.id,
            )
        )

    receipt.status = ReceiptStatus.CONFIRMED.value
    receipt.confirmed_at = utcnow()
    receipt.confirmed_by_id = staff.id
    audit(
        uow,
        staff,
        "RECEIPT_CONFIRM",
        ("StockReceipt", receipt.id),
        {"status": ReceiptStatus.DRAFT.value},
        {"status": ReceiptStatus.CONFIRMED.value, "items": qty_by_variant},
    )
    uow.commit()
    return _build_receipt_dict(receipt, receipt_items)


def list_receipts(uow: UnitOfWorkProtocol, page: int, page_size: int) -> tuple[list[dict], int]:
    receipts, total = uow.receipts.list_paginated(page=page, page_size=page_size)
    items_map = uow.receipts.list_items_map([r.id for r in receipts])
    return [_build_receipt_dict(r, items_map.get(r.id, [])) for r in receipts], total


def adjust_stock(
    uow: UnitOfWorkProtocol,
    admin: User,
    variant_id: str,
    quantity_delta: int,
    reason: str,
) -> StockAdjustment:
    variant = uow.variants.get_by_id(variant_id)
    if variant is None:
        raise business_error("NOT_FOUND", "Biến thể không tồn tại", 404)

    invs = uow.inventories.lock_by_variants([variant_id])
    inv = invs[variant_id]
    held = int(inv.held_qty or 0)
    new_qty = assert_adjustment_valid(inv.on_hand_qty, held, quantity_delta)
    assert_held_invariant(new_qty, held, variant_id)

    adj = StockAdjustment(
        variant_id=variant_id,
        admin_id=admin.id,
        quantity_delta=quantity_delta,
        reason=reason,
        qty_before=inv.on_hand_qty,
        qty_after=new_qty,
    )
    qty_before = inv.on_hand_qty
    uow.adjustments.add(adj)
    uow.flush()
    inv.on_hand_qty = new_qty
    uow.stock_movements.add(
        StockMovement(
            variant_id=variant_id,
            delta=quantity_delta,
            reason=StockMovementReason.ADJUSTMENT.value,
            ref_type="StockAdjustment",
            ref_id=adj.id,
            on_hand_after=new_qty,
            actor_user_id=admin.id,
        )
    )
    if quantity_delta < 0:
        prod = uow.products.get_by_id(variant.product_id)
        enqueue_low_stock_alert_if_needed(
            uow,
            variant=variant,
            inv=inv,
            product_name=prod.name if prod else None,
        )
    audit(
        uow,
        admin,
        "STOCK_ADJUST",
        ("Inventory", inv.id),
        {"variant_id": variant_id, "on_hand_qty": qty_before},
        {"variant_id": variant_id, "on_hand_qty": new_qty, "delta": quantity_delta, "reason": reason},
    )
    uow.commit()
    return adj


def list_adjustments(uow: UnitOfWorkProtocol, page: int, page_size: int) -> tuple[list[StockAdjustment], int]:
    items, total = uow.adjustments.list_paginated(page=page, page_size=page_size)
    return list(items), total


def inventory_items(
    uow: UnitOfWorkProtocol,
    page: int,
    page_size: int,
    *,
    sort_by: Optional[str] = None,
    sort_dir: str = "desc",
) -> tuple[list[dict], int]:
    """Read-only paginated inventory projection (never mutates DB on GET)."""
    variants, total = uow.variants.list_active_paginated(
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    variant_ids = [v.id for v in variants]
    invs = uow.inventories.readonly_map(variant_ids)
    products = uow.products.get_by_ids([v.product_id for v in variants])

    items = []
    for v in variants:
        inv = invs.get(v.id)
        on_hand = inv.on_hand_qty if inv is not None else 0
        held_qty = int(inv.held_qty or 0) if inv is not None else 0
        product = products.get(v.product_id)
        items.append(
            {
                "variant_id": v.id,
                "sku": v.sku,
                "on_hand_qty": on_hand,
                "held_qty": held_qty,
                "available_qty": available_for(on_hand, held_qty),
                "product_name": product.name if product else None,
                "variant_name": v.variant_name,
            }
        )
    return items, total


def reconcile_inventory(
    uow: UnitOfWorkProtocol,
    *,
    actor: Optional[User] = None,
) -> list[dict]:
    """Reconcile inventories.held_qty against SUM(HELD stock_reservations)."""
    drifts = uow.inventories.reconcile_held_qty()
    for d in drifts:
        logger.warning(
            "Inventory held_qty drift detected and corrected",
            extra={
                "error_code": "INVENTORY_HELD_DRIFT",
                "details": d,
            },
        )
    if drifts and actor is not None:
        audit(
            uow,
            actor,
            "INVENTORY_RECONCILE",
            ("Inventory", "batch"),
            None,
            {"drift_count": len(drifts), "drifts": drifts},
        )
    uow.commit()
    return drifts


def list_stock_movements(
    uow: UnitOfWorkProtocol,
    *,
    variant_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[StockMovement], int]:
    from_dt = _parse_date_boundary(from_date, end_of_day=False)
    to_dt = _parse_date_boundary(to_date, end_of_day=True)
    items, total = uow.stock_movements.list_paginated(
        variant_id=variant_id,
        from_dt=from_dt,
        to_dt=to_dt,
        page=page,
        page_size=page_size,
    )
    return list(items), total


def list_low_stock_items(
    uow: UnitOfWorkProtocol,
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    default_threshold = get_settings().LOW_STOCK_DEFAULT
    return uow.inventories.list_low_stock(
        default_threshold=default_threshold,
        page=page,
        page_size=page_size,
    )


def _parse_date_boundary(raw: Optional[str], *, end_of_day: bool) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        parsed_date = date.fromisoformat(text[:10])
    except ValueError as exc:
        raise business_error("VALIDATION_ERROR", f"Định dạng ngày không hợp lệ: {raw}", 422) from exc
    boundary_time = time(23, 59, 59, 999999) if end_of_day else time.min
    return datetime.combine(parsed_date, boundary_time, tzinfo=timezone.utc)


def revenue_report(
    uow: UnitOfWorkProtocol,
    from_date: Optional[str],
    to_date: Optional[str],
    *,
    source: Optional[str] = None,
) -> dict:
    """Revenue = COMPLETED + PAID orders, aggregated in SQL + daily_sales_summary."""
    from_dt = _parse_date_boundary(from_date, end_of_day=False)
    to_dt = _parse_date_boundary(to_date, end_of_day=True)
    rows = uow.orders.aggregate_revenue_by_day_source(
        from_dt=from_dt, to_dt=to_dt, source=source
    )

    total_revenue = 0
    completed_paid = 0
    by_source: dict[str, int] = {}
    series: dict[str, int] = {}
    for row in rows:
        day_key = str(row["date"])
        src = str(row["source"])
        cnt = int(row["orders_count"])
        rev = int(row["revenue_vnd"])
        total_revenue += rev
        completed_paid += cnt
        by_source[src] = by_source.get(src, 0) + cnt
        series[day_key] = series.get(day_key, 0) + rev

    return {
        "from_date": from_date,
        "to_date": to_date,
        "total_revenue_vnd": total_revenue,
        "completed_paid_orders": completed_paid,
        "by_source": by_source,
        "series": [{"date": k, "revenue_vnd": v} for k, v in sorted(series.items())],
        "breakdown": rows,
    }


def top_products_report(
    uow: UnitOfWorkProtocol,
    from_date: Optional[str],
    to_date: Optional[str],
    *,
    source: Optional[str] = None,
    sort_by: str = "qty",
    limit: int = 10,
) -> dict:
    from_dt = _parse_date_boundary(from_date, end_of_day=False)
    to_dt = _parse_date_boundary(to_date, end_of_day=True)
    items = uow.orders.top_products(
        from_dt=from_dt, to_dt=to_dt, source=source, sort_by=sort_by, limit=limit
    )
    return {
        "from_date": from_date,
        "to_date": to_date,
        "sort_by": sort_by,
        "items": items,
    }


def rebuild_sales_summary(
    uow: UnitOfWorkProtocol,
    dates: Optional[list[date]] = None,
) -> int:
    today = utcnow().date()
    target_dates = dates if dates is not None else [today - timedelta(days=1), today]
    count = uow.orders.rebuild_daily_sales_summary(target_dates)
    uow.commit()
    return count


def render_csv_with_bom(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Render UTF-8 CSV prefixed with BOM so Microsoft Excel opens Vietnamese cleanly."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render_xlsx_bytes(sheet_name: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    """Render an Excel .xlsx workbook in memory."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = sheet_name[:31]
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
