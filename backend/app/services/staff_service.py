"""Staff fulfillment and counter-sale application service (docs/05 §6, 07 §2, §8)."""
from __future__ import annotations

from datetime import timedelta, timezone
import html
from typing import List, Optional

from app.core.config import get_settings
from app.core.enums import (
    Fulfillment,
    OrderSource,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    StockMovementReason,
)
from app.core.errors import business_error
from app.core.features import ensure_feature_enabled
from app.core.metrics import ORDERS_CREATED_TOTAL
from app.core.time import ensure_utc, utcnow
from app.domain import compute_subtotal, counter_order_code, pickup_deadline_from_ready
from app.domain.stock import assert_available, assert_held_invariant
from app.models import Order, OrderItem, Payment, StockMovement, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit
from app.services.order_service import cancel_and_release_order, validate_active_catalog_items
from app.services.outbox_service import (
    enqueue_low_stock_alert_if_needed,
    enqueue_order_completed_email,
    enqueue_order_dispatched_email,
    enqueue_order_ready_email,
)


def _lock_order_and_items(uow: UnitOfWorkProtocol, order_id: str) -> tuple[Order, list[OrderItem]]:
    order = uow.orders.get_with_lock(order_id)
    if order is None:
        raise business_error("NOT_FOUND", "Không tìm thấy đơn hàng", 404)
    items = list(uow.orders.list_items(order.id))
    return order, items


def _ship_out_stock(
    uow: UnitOfWorkProtocol,
    order_id: str,
    items: list[OrderItem],
    *,
    actor: Optional[User] = None,
) -> None:
    """Fulfill HELD reservations and decrement physical on_hand_qty idempotently."""
    order_item_ids = [item.id for item in items]
    held_reservations = list(uow.inventories.list_held_reservations(order_item_ids))
    if not held_reservations:
        return

    variant_by_item_id = {item.id: item.variant_id for item in items}
    qty_by_variant: dict[str, int] = {}
    for res in held_reservations:
        vid = variant_by_item_id[res.order_item_id]
        qty_by_variant[vid] = qty_by_variant.get(vid, 0) + res.quantity

    invs = uow.inventories.lock_by_variants(list(qty_by_variant.keys()))
    variants = uow.variants.get_by_ids(list(qty_by_variant.keys()))
    for vid, qty in qty_by_variant.items():
        new_on_hand = invs[vid].on_hand_qty - qty
        new_held = int(invs[vid].held_qty or 0) - qty
        assert_held_invariant(new_on_hand, new_held, vid)
        invs[vid].on_hand_qty = new_on_hand
        invs[vid].held_qty = new_held
        uow.stock_movements.add(
            StockMovement(
                variant_id=vid,
                delta=-qty,
                reason=StockMovementReason.SALE.value,
                ref_type="Order",
                ref_id=order_id,
                on_hand_after=new_on_hand,
                actor_user_id=actor.id if actor else None,
            )
        )
        v = variants.get(vid)
        if v is not None:
            enqueue_low_stock_alert_if_needed(uow, variant=v, inv=invs[vid])
    uow.inventories.fulfill_held(order_item_ids)
    uow.flush()


def _notify_customer_order(uow: UnitOfWorkProtocol, order: Order, fn) -> None:
    if not order.customer_id:
        return
    customer = uow.users.get_by_id(order.customer_id)
    if customer is not None:
        fn(uow, customer, order)


def dispatch_order(
    uow: UnitOfWorkProtocol,
    order_id: str,
    staff: User,
    *,
    carrier: str,
    tracking_code: str,
) -> Order:
    carrier_clean = (carrier or "").strip()
    tracking_clean = (tracking_code or "").strip()
    if not carrier_clean or not tracking_clean:
        raise business_error(
            "VALIDATION_ERROR",
            "Giao hàng bắt buộc nhập đơn vị vận chuyển và mã vận đơn",
            422,
        )

    order, items = _lock_order_and_items(uow, order_id)
    if order.fulfillment != Fulfillment.DELIVERY.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Chỉ đơn giao tận nơi mới dispatch", 409)
    if order.status != OrderStatus.PENDING_FULFILLMENT.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn không ở trạng thái chờ giao", 409)

    before_status = order.status
    now = utcnow()
    _ship_out_stock(uow, order.id, items, actor=staff)
    order.status = OrderStatus.IN_DELIVERY.value
    order.dispatched_at = now
    order.carrier = carrier_clean
    order.tracking_code = tracking_clean
    order.shipped_at = now
    _notify_customer_order(uow, order, enqueue_order_dispatched_email)
    audit(
        uow,
        staff,
        "ORDER_DISPATCH",
        ("Order", order.id),
        {"status": before_status},
        {"status": order.status, "carrier": carrier_clean, "tracking_code": tracking_clean},
    )
    uow.commit()
    return uow.orders.get_by_id(order.id) or order


def mark_pickup_ready(uow: UnitOfWorkProtocol, order_id: str, staff: User) -> Order:
    order, _ = _lock_order_and_items(uow, order_id)
    if order.fulfillment != Fulfillment.PICKUP.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Chỉ đơn nhận tại cửa hàng mới mark-ready", 409)
    if order.status != OrderStatus.PENDING_FULFILLMENT.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn không ở trạng thái chờ nhận", 409)

    settings = get_settings()
    now = utcnow()
    order.status = OrderStatus.READY_FOR_PICKUP.value
    order.ready_at = now
    order.pickup_deadline_at = pickup_deadline_from_ready(now, settings.PICKUP_HOLD_HOURS)
    _notify_customer_order(uow, order, enqueue_order_ready_email)
    uow.commit()
    return uow.orders.get_by_id(order.id) or order


def _collect_unpaid_offline_payment(
    payment: Optional[Payment],
    *,
    expected_method: str,
    payment_collected: Optional[bool],
    missing_message: str,
) -> None:
    if payment is not None and payment.method == expected_method and payment.status == PaymentStatus.UNPAID.value:
        if not payment_collected:
            raise business_error("UNPROCESSABLE", missing_message, 422)
        payment.status = PaymentStatus.PAID.value
        payment.paid_at = utcnow()


def complete_order(
    uow: UnitOfWorkProtocol,
    order_id: str,
    staff: User,
    payment_collected: Optional[bool],
) -> Order:
    order, items = _lock_order_and_items(uow, order_id)
    payment = uow.payments.get_by_order_id(order.id)

    if order.fulfillment == Fulfillment.DELIVERY.value:
        if order.status != OrderStatus.IN_DELIVERY.value:
            raise business_error("INVALID_ORDER_TRANSITION", "Chỉ đơn đang giao mới hoàn tất", 409)
        _collect_unpaid_offline_payment(
            payment,
            expected_method=PaymentMethod.COD.value,
            payment_collected=payment_collected,
            missing_message="Chưa xác nhận đã thu tiền COD",
        )
    elif order.fulfillment == Fulfillment.PICKUP.value:
        if (
            payment is not None
            and payment.method == PaymentMethod.STORE.value
            and payment.status == PaymentStatus.UNPAID.value
        ):
            ensure_feature_enabled("FEATURE_PAY_AT_STORE", status_code=422)
        if order.status != OrderStatus.READY_FOR_PICKUP.value:
            raise business_error("INVALID_ORDER_TRANSITION", "Chỉ đơn đã sẵn sàng mới hoàn tất", 409)
        _collect_unpaid_offline_payment(
            payment,
            expected_method=PaymentMethod.STORE.value,
            payment_collected=payment_collected,
            missing_message="Chưa xác nhận đã thu tiền tại cửa hàng",
        )
        _ship_out_stock(uow, order.id, items, actor=staff)
    else:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn tại quầy không dùng complete", 409)

    before_status = order.status
    order.status = OrderStatus.COMPLETED.value
    order.completed_at = utcnow()
    _notify_customer_order(uow, order, enqueue_order_completed_email)
    audit(
        uow,
        staff,
        "ORDER_COMPLETE",
        ("Order", order.id),
        {"status": before_status},
        {"status": order.status, "payment_status": payment.status if payment else None},
    )
    uow.commit()
    return uow.orders.get_by_id(order.id) or order


def cancel_overdue_pickup(uow: UnitOfWorkProtocol, order_id: str, staff: User) -> Order:
    order, _ = _lock_order_and_items(uow, order_id)
    if order.fulfillment != Fulfillment.PICKUP.value or order.status != OrderStatus.READY_FOR_PICKUP.value:
        raise business_error(
            "INVALID_ORDER_TRANSITION",
            "Chỉ đơn nhận tại cửa hàng đang sẵn sàng mới hủy quá hạn",
            409,
        )
    deadline = ensure_utc(order.pickup_deadline_at)
    if deadline is None or utcnow() < deadline:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn chưa quá hạn nhận hàng", 409)

    before_status = order.status
    cancel_and_release_order(
        uow,
        order,
        reason="Hủy do quá hạn nhận tại cửa hàng",
        refund_note="Hoàn tiền giả lập khi hủy đơn nhận tại cửa hàng quá hạn",
    )
    audit(
        uow,
        staff,
        "ORDER_STAFF_CANCEL",
        ("Order", order.id),
        {"status": before_status},
        {"status": order.status, "reason": order.cancel_reason},
    )
    uow.commit()
    return uow.orders.get_by_id(order.id) or order


def create_counter_order(
    uow: UnitOfWorkProtocol,
    staff: User,
    items: List[dict],
    payment_collected: bool,
    *,
    auto_commit: bool = True,
) -> Order:
    """Counter sale: atomic create+complete, direct on_hand decrement, no reservation."""
    if not payment_collected:
        raise business_error("UNPROCESSABLE", "Bán tại quầy phải xác nhận đã thu tiền", 422)

    qty_by_variant: dict[str, int] = {}
    for item in items:
        vid = item["variant_id"]
        qty_by_variant[vid] = qty_by_variant.get(vid, 0) + item["quantity"]

    variant_ids = list(qty_by_variant.keys())
    variants, products = validate_active_catalog_items(uow, variant_ids, inactive_product_status=404)

    invs = uow.inventories.lock_by_variants(variant_ids)
    for vid, qty in qty_by_variant.items():
        assert_available(invs[vid].on_hand_qty, int(invs[vid].held_qty or 0), qty, vid)

    subtotal = compute_subtotal([(qty, variants[vid].price_vnd) for vid, qty in qty_by_variant.items()])
    now = utcnow()
    order = Order(
        order_code=counter_order_code(),
        customer_id=None,
        source=OrderSource.COUNTER.value,
        fulfillment=Fulfillment.COUNTER.value,
        status=OrderStatus.COMPLETED.value,
        subtotal_vnd=subtotal,
        shipping_fee_vnd=0,
        total_amount_vnd=subtotal,
        created_by_staff_id=staff.id,
        completed_at=now,
    )
    uow.orders.add(order)
    uow.flush()

    for vid, qty in qty_by_variant.items():
        variant = variants[vid]
        product = products[variant.product_id]
        uow.orders.add_item(
            OrderItem(
                order_id=order.id,
                variant_id=vid,
                quantity=qty,
                unit_price_snapshot_vnd=variant.price_vnd,
                product_name_snapshot=product.name,
                variant_name_snapshot=variant.variant_name,
                sku_snapshot=variant.sku,
            )
        )
        new_on_hand = invs[vid].on_hand_qty - qty
        assert_held_invariant(new_on_hand, int(invs[vid].held_qty or 0), vid)
        invs[vid].on_hand_qty = new_on_hand
        uow.stock_movements.add(
            StockMovement(
                variant_id=vid,
                delta=-qty,
                reason=StockMovementReason.COUNTER_SALE.value,
                ref_type="Order",
                ref_id=order.id,
                on_hand_after=new_on_hand,
                actor_user_id=staff.id,
            )
        )
        enqueue_low_stock_alert_if_needed(
            uow,
            variant=variant,
            inv=invs[vid],
            product_name=product.name,
        )

    uow.payments.add_payment(
        Payment(
            order_id=order.id,
            method=PaymentMethod.STORE.value,
            amount_vnd=subtotal,
            status=PaymentStatus.PAID.value,
            paid_at=now,
        )
    )
    audit(
        uow,
        staff,
        "COUNTER_ORDER_CREATE",
        ("Order", order.id),
        None,
        {"order_code": order.order_code, "total_amount_vnd": subtotal},
    )
    if auto_commit:
        uow.commit()
    else:
        uow.flush()
    ORDERS_CREATED_TOTAL.labels(source=OrderSource.COUNTER.value).inc()
    return uow.orders.get_by_id(order.id) or order


def lookup_variant_by_code(uow: UnitOfWorkProtocol, code: str) -> dict:
    """Exact lookup by SKU or barcode for counter POS scanner."""
    cleaned = (code or "").strip()
    if not cleaned:
        raise business_error("VALIDATION_ERROR", "Vui lòng nhập mã SKU hoặc barcode", 422)
    variant = uow.variants.lookup_by_code(cleaned)
    if variant is None:
        raise business_error("NOT_FOUND", f"Không tìm thấy sản phẩm với mã: {cleaned}", 404)
    product = uow.products.get_by_id(variant.product_id)
    invs = uow.inventories.readonly_map([variant.id])
    inv = invs.get(variant.id)
    on_hand = inv.on_hand_qty if inv else 0
    held = int(inv.held_qty or 0) if inv else 0
    return {
        "variant_id": variant.id,
        "product_id": variant.product_id,
        "product_name": product.name if product else "",
        "variant_name": variant.variant_name,
        "sku": variant.sku,
        "barcode": getattr(variant, "barcode", None),
        "price_vnd": variant.price_vnd,
        "available_qty": max(0, on_hand - held),
        "status": variant.status,
        "image_url": product.image_url if product else None,
    }


def render_order_receipt_html(uow: UnitOfWorkProtocol, order_id: str) -> str:
    """Render printable 80mm thermal HTML receipt for a staff/counter/online order."""
    order = uow.orders.get_by_id(order_id)
    if order is None:
        raise business_error("NOT_FOUND", "Không tìm thấy đơn hàng", 404)
    if order.source == OrderSource.COUNTER.value:
        ensure_feature_enabled("FEATURE_COUNTER_SALE")
    vn_tz = timezone(timedelta(hours=7))
    ts = ensure_utc(order.completed_at or order.created_at) or utcnow()
    ts_str = ts.astimezone(vn_tz).strftime("%d/%m/%Y %H:%M")

    rows_html = []
    for item in order.items:
        line_total = item.quantity * item.unit_price_snapshot_vnd
        rows_html.append(
            "<tr>"
            f"<td><div class='name'>{html.escape(item.product_name_snapshot)}</div>"
            f"<div class='meta'>{html.escape(item.variant_name_snapshot)} · {html.escape(item.sku_snapshot)}</div></td>"
            f"<td class='num'>{item.quantity}</td>"
            f"<td class='num'>{line_total:,}đ</td>"
            "</tr>"
        )
    payment_label = (
        f"{order.payment.method} ({order.payment.status})" if order.payment else "—"
    )
    customer_line = (
        f"<div>Khách: {html.escape(order.recipient_name_snapshot)}</div>"
        if order.recipient_name_snapshot
        else "<div>Khách lẻ tại quầy</div>"
    )
    return (
        "<!doctype html><html lang='vi'><head><meta charset='utf-8'/>"
        f"<title>Hóa đơn {html.escape(order.order_code)}</title>"
        "<style>"
        "@page { size: 80mm auto; margin: 4mm; }"
        "body { font-family: 'Courier New', monospace; width: 72mm; margin: 0 auto; padding: 6px; color: #000; font-size: 12px; }"
        "h1 { font-size: 16px; text-align: center; margin: 0 0 2px; }"
        ".sub { text-align: center; font-size: 11px; margin-bottom: 8px; }"
        ".sep { border-top: 1px dashed #000; margin: 6px 0; }"
        "table { width: 100%; border-collapse: collapse; font-size: 11px; }"
        "th, td { padding: 3px 0; vertical-align: top; text-align: left; }"
        ".num { text-align: right; white-space: nowrap; }"
        ".meta { font-size: 10px; color: #333; }"
        ".tot { font-size: 14px; font-weight: bold; display: flex; justify-content: space-between; margin-top: 4px; }"
        "@media print { .no-print { display: none; } }"
        "</style></head><body>"
        "<h1>22Tech</h1>"
        "<div class='sub'>Cửa hàng thiết bị công nghệ<br/>HÓA ĐƠN BÁN HÀNG</div>"
        "<div class='sep'></div>"
        f"<div>Mã đơn: <strong>{html.escape(order.order_code)}</strong></div>"
        f"<div>Ngày: {html.escape(ts_str)}</div>"
        f"<div>Kênh: {html.escape(order.source)} · {html.escape(order.status)}</div>"
        f"{customer_line}"
        "<div class='sep'></div>"
        "<table><thead><tr><th>Sản phẩm</th><th class='num'>SL</th><th class='num'>T.Tiền</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table>"
        "<div class='sep'></div>"
        f"<div>Tạm tính: <span style='float:right'>{order.subtotal_vnd:,}đ</span></div>"
        f"<div>Phí ship: <span style='float:right'>{order.shipping_fee_vnd:,}đ</span></div>"
        f"<div class='tot'><span>TỔNG CỘNG</span><span>{order.total_amount_vnd:,}đ</span></div>"
        f"<div style='margin-top:4px'>Thanh toán: {html.escape(payment_label)}</div>"
        "<div class='sep'></div>"
        "<div class='sub'>Cảm ơn quý khách đã mua hàng tại 22Tech!</div>"
        "<div class='no-print' style='text-align:center;margin-top:10px'>"
        "<button onclick='window.print()'>In hóa đơn</button></div>"
        "</body></html>"
    )
