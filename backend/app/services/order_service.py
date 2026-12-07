"""Order / checkout / cancel application service (docs/04 §4, 05 §4, 07 §2, §5)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional, Sequence

from app.core.config import get_settings
from app.core.enums import (
    Fulfillment,
    ItemStatus,
    OrderSource,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    ReservationStatus,
)
from app.core.errors import business_error
from app.core.metrics import ORDERS_CREATED_TOTAL
from app.core.time import utcnow
from app.domain import (
    can_customer_cancel,
    check_combo,
    compute_subtotal,
    initial_order_status_for,
    next_action_for,
    order_code,
)
from app.domain.stock import assert_available, assert_held_invariant
from app.models import (
    Address,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductVariant,
    StockReservation,
    User,
)
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.cart_service import select_cart_items
from app.services.outbox_service import (
    enqueue_low_stock_alert_if_needed,
    enqueue_order_cancelled_email,
    enqueue_order_payment_expired_email,
    enqueue_order_placed_email,
)
from app.services.shipping_service import compute_shipping_quote


def validate_active_catalog_items(
    uow: UnitOfWorkProtocol,
    variant_ids: list[str],
    *,
    inactive_product_status: int = 422,
) -> tuple[dict[str, ProductVariant], dict[str, Product]]:
    """Load and validate that all requested variants and their parent products are ACTIVE."""
    variants = uow.variants.get_by_ids(variant_ids)
    for vid in variant_ids:
        variant = variants.get(vid)
        if variant is None or variant.status != ItemStatus.ACTIVE.value:
            raise business_error("NOT_FOUND", "Có biến thể đã ngừng bán hoặc không tồn tại", 404)

    products = uow.products.get_by_ids([v.product_id for v in variants.values()])
    for vid in variant_ids:
        product = products.get(variants[vid].product_id)
        if product is None or product.status != ItemStatus.ACTIVE.value:
            raise business_error(
                "UNPROCESSABLE" if inactive_product_status == 422 else "NOT_FOUND",
                "Có sản phẩm đã ngừng bán",
                inactive_product_status,
            )
    return variants, products


def cancel_and_release_order(
    uow: UnitOfWorkProtocol,
    order: Order,
    *,
    reason: Optional[str],
    refund_note: Optional[str] = None,
    now: Optional[datetime] = None,
    email_kind: str = "ORDER_CANCELLED",
) -> Order:
    """Shared atomic transition: release HELD stock, mark CANCELLED, refund if PAID."""
    ts = now or utcnow()
    items = list(uow.orders.list_items(order.id))
    order_item_ids = [oi.id for oi in items]
    held_reservations = list(uow.inventories.list_held_reservations(order_item_ids))
    if held_reservations:
        variant_by_item_id = {oi.id: oi.variant_id for oi in items}
        qty_by_variant: dict[str, int] = {}
        for res in held_reservations:
            vid = variant_by_item_id.get(res.order_item_id)
            if vid:
                qty_by_variant[vid] = qty_by_variant.get(vid, 0) + res.quantity
        if qty_by_variant:
            invs = uow.inventories.lock_by_variants(list(qty_by_variant.keys()))
            for vid, qty in qty_by_variant.items():
                new_held = int(invs[vid].held_qty or 0) - qty
                assert_held_invariant(invs[vid].on_hand_qty, new_held, vid)
                invs[vid].held_qty = new_held
        uow.inventories.release_held(order_item_ids)

    order.status = OrderStatus.CANCELLED.value
    order.cancelled_at = ts
    order.cancel_reason = reason

    payment = uow.payments.get_by_order_id(order.id)
    if payment is not None and payment.status == PaymentStatus.PAID.value:
        payment.status = PaymentStatus.REFUNDED.value
        payment.refunded_at = ts
        if refund_note:
            payment.refund_note = refund_note

    if order.customer_id:
        customer = uow.users.get_by_id(order.customer_id)
        if customer is not None:
            if email_kind == "ORDER_PAYMENT_EXPIRED":
                enqueue_order_payment_expired_email(uow, customer, order, reason=reason)
            else:
                enqueue_order_cancelled_email(uow, customer, order, reason=reason)

    uow.flush()
    return order


def _resolve_delivery_address(
    uow: UnitOfWorkProtocol,
    user: User,
    fulfillment: str,
    address_id: Optional[str],
) -> Optional[Address]:
    if fulfillment != Fulfillment.DELIVERY.value:
        return None
    if address_id is None:
        raise business_error("UNPROCESSABLE", "Đặt hàng giao tận nơi bắt buộc chọn địa chỉ", 422)
    address = uow.addresses.get_by_id(address_id)
    if address is None or address.user_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Địa chỉ không hợp lệ", 404)
    return address


def create_online_order(
    uow: UnitOfWorkProtocol,
    user: User,
    fulfillment: str,
    payment_method: str,
    address_id: Optional[str],
    *,
    cart_item_ids: Optional[Sequence[str]] = None,
    auto_commit: bool = True,
) -> tuple[Order, str]:
    """Atomic online checkout: validate combo, lock stock, snapshot prices, create order+payment."""
    combo = check_combo(fulfillment, payment_method)
    if not combo.allowed:
        raise business_error("UNPROCESSABLE", combo.reason, 422)

    address = _resolve_delivery_address(uow, user, fulfillment, address_id)

    cart = uow.carts.get_by_user_with_lock(user.id)
    all_items = list(uow.carts.list_items(cart.id)) if cart else []
    items, selected_ids = select_cart_items(
        all_items,
        cart_item_ids,
        get_id=lambda it: it.id,
        empty_selection_message="Vui lòng chọn ít nhất một sản phẩm để đặt hàng",
    )
    if not items:
        raise business_error("UNPROCESSABLE", "Giỏ hàng trống", 422)

    quantities: dict[str, int] = {}
    for item in items:
        quantities[item.variant_id] = quantities.get(item.variant_id, 0) + item.quantity

    variant_ids = list(quantities.keys())
    variants, products = validate_active_catalog_items(uow, variant_ids, inactive_product_status=422)

    invs = uow.inventories.lock_by_variants(variant_ids)
    for vid, qty in quantities.items():
        assert_available(invs[vid].on_hand_qty, int(invs[vid].held_qty or 0), qty, vid)

    subtotal = compute_subtotal([(qty, variants[vid].price_vnd) for vid, qty in quantities.items()])
    total_items = sum(quantities.values())
    quote = compute_shipping_quote(
        uow,
        fulfillment=fulfillment,
        province_code=getattr(address, "province_code", None) if address else None,
        subtotal_vnd=subtotal,
        item_count=total_items,
    )
    shipping_fee = quote.fee_vnd
    total_amount = subtotal + shipping_fee
    now = utcnow()
    settings = get_settings()

    order = Order(
        order_code=order_code(),
        customer_id=user.id,
        source=OrderSource.ONLINE.value,
        fulfillment=fulfillment,
        status=initial_order_status_for(fulfillment, payment_method).value,
        recipient_name_snapshot=address.recipient_name if address else None,
        phone_snapshot=address.phone if address else None,
        address_snapshot=address.full_address if address else None,
        subtotal_vnd=subtotal,
        shipping_fee_vnd=shipping_fee,
        total_amount_vnd=total_amount,
        payment_deadline_at=(
            now + timedelta(minutes=settings.SANDBOX_PAYMENT_TIMEOUT_MINUTES)
            if payment_method == PaymentMethod.SANDBOX.value
            else None
        ),
    )
    uow.orders.add(order)
    uow.flush()

    for vid, qty in quantities.items():
        variant = variants[vid]
        product = products[variant.product_id]
        oi = OrderItem(
            order_id=order.id,
            variant_id=vid,
            quantity=qty,
            unit_price_snapshot_vnd=variant.price_vnd,
            product_name_snapshot=product.name,
            variant_name_snapshot=variant.variant_name,
            sku_snapshot=variant.sku,
        )
        uow.orders.add_item(oi)
        uow.flush()
        new_held = int(invs[vid].held_qty or 0) + qty
        assert_held_invariant(invs[vid].on_hand_qty, new_held, vid)
        invs[vid].held_qty = new_held
        uow.inventories.add_reservation(
            StockReservation(
                order_item_id=oi.id,
                variant_id=vid,
                quantity=qty,
                status=ReservationStatus.HELD.value,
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
            method=payment_method,
            amount_vnd=total_amount,
            status=PaymentStatus.UNPAID.value,
        )
    )
    assert cart is not None
    if selected_ids is not None:
        uow.carts.delete_items_by_ids(cart.id, selected_ids)
    else:
        uow.carts.clear_items(cart.id)
    enqueue_order_placed_email(uow, user, order)
    if auto_commit:
        uow.commit()
    else:
        uow.flush()
    ORDERS_CREATED_TOTAL.labels(source=OrderSource.ONLINE.value).inc()

    hydrated = uow.orders.get_by_id(order.id)
    return (hydrated or order), next_action_for(fulfillment, payment_method)


def cancel_customer_order(
    uow: UnitOfWorkProtocol,
    user: User,
    order_id: str,
    reason: Optional[str],
) -> Order:
    order = uow.orders.get_with_lock(order_id)
    if order is None or order.customer_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy đơn hàng", 404)
    if order.source == OrderSource.COUNTER.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn tại quầy không được hủy bởi khách", 409)
    if not can_customer_cancel(order.status):
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn không thể hủy ở trạng thái hiện tại", 409)

    payment = uow.payments.get_by_order_id(order.id)
    if order.status == OrderStatus.PENDING_PAYMENT.value and payment is not None:
        if uow.payments.list_pending_attempts(payment.id):
            payment.requires_review = True
            uow.commit()
            raise business_error(
                "PAYMENT_ATTEMPT_PENDING",
                "Còn giao dịch thanh toán đang xác minh, vui lòng thử lại sau",
                409,
            )

    cancel_and_release_order(
        uow,
        order,
        reason=reason,
        refund_note="Hoàn tiền giả lập nội bộ (docs/01 §2, docs/07 §3)",
    )
    uow.commit()
    return uow.orders.get_by_id(order.id) or order


def get_customer_order(uow: UnitOfWorkProtocol, user: User, order_id: str) -> Order:
    order = uow.orders.get_by_id(order_id)
    if order is None or order.customer_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy đơn hàng", 404)
    return order


def list_customer_orders(
    uow: UnitOfWorkProtocol, user: User, page: int, page_size: int
) -> tuple[list[Order], int]:
    items, total = uow.orders.list_by_customer(user.id, page=page, page_size=page_size)
    return list(items), total


def list_staff_orders(
    uow: UnitOfWorkProtocol,
    *,
    status: Optional[str] = None,
    source: Optional[str] = None,
    fulfillment: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Order], int]:
    items, total = uow.orders.list_staff(
        status=status,
        source=source,
        fulfillment=fulfillment,
        page=page,
        page_size=page_size,
    )
    return list(items), total


def get_staff_order(uow: UnitOfWorkProtocol, order_id: str) -> Order:
    order = uow.orders.get_by_id(order_id)
    if order is None:
        raise business_error("NOT_FOUND", "Không tìm thấy đơn hàng", 404)
    return order
