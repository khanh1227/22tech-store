"""Payment application service: sandbox attempts, IPN/return handling, QueryDR reconciliation."""
from __future__ import annotations

from datetime import datetime
import json
import logging
from typing import Any, Optional, Union

from app.core.config import get_settings
from app.core.enums import (
    AttemptStatus,
    OrderStatus,
    PaymentEventType,
    PaymentMethod,
    PaymentStatus,
    ReviewResolutionAction,
)
from app.core.errors import business_error
from app.core.metrics import IPN_TOTAL
from app.core.time import ensure_utc, utcnow
from app.domain import is_terminal, txn_ref
from app.integrations import vnpay
from app.integrations.vnpay import Gateway, format_vn_datetime
from app.models import Order, Payment, PaymentAttempt, PaymentEvent, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.repositories.uow import as_uow
from app.services.audit_service import audit
from app.services.order_service import cancel_and_release_order
from app.services.outbox_service import enqueue_order_paid_email

logger = logging.getLogger("httt01.payments")


def _enqueue_paid_email_for_order(uow: UnitOfWorkProtocol, order: Order) -> None:
    if not order.customer_id:
        return
    customer = uow.users.get_by_id(order.customer_id)
    if customer is not None:
        enqueue_order_paid_email(uow, customer, order)


def _strip_secure_hash(payload: dict[str, Any]) -> str:
    cleaned = {k: v for k, v in payload.items() if k != "vnp_SecureHash"}
    return json.dumps(cleaned, ensure_ascii=False, default=str)


def _record_event(
    uow: UnitOfWorkProtocol,
    *,
    attempt_id: Optional[str],
    provider: str,
    event_type: str,
    txn_ref_val: Optional[str],
    provider_txn_id: Optional[str],
    response_code: Optional[str],
    transaction_status: Optional[str],
    payload: dict[str, Any],
    signature_valid: bool,
) -> PaymentEvent:
    event = PaymentEvent(
        payment_attempt_id=attempt_id,
        provider=provider,
        event_type=event_type,
        txn_ref=txn_ref_val,
        provider_txn_id=provider_txn_id,
        response_code=response_code,
        transaction_status=transaction_status,
        payload_json=_strip_secure_hash(payload),
        signature_valid=signature_valid,
    )
    return uow.payments.add_event(event)


def get_order_payment_owner(uow: UnitOfWorkProtocol, user: User, order_id: str) -> Order:
    order = uow.orders.get_by_id(order_id)
    if order is None or order.customer_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy đơn hàng", 404)
    return order


def get_payment_overview(
    uow: UnitOfWorkProtocol, user: User, order_id: str
) -> tuple[Payment, list[PaymentAttempt]]:
    order = get_order_payment_owner(uow, user, order_id)
    payment = uow.payments.get_by_order_id(order.id)
    if payment is None:
        raise business_error("NOT_FOUND", "Không tìm thấy thông tin thanh toán", 404)
    attempts = list(uow.payments.list_attempts(payment.id))
    return payment, attempts


def start_sandbox_attempt(
    uow: UnitOfWorkProtocol,
    user: User,
    order_id: str,
    gateway: Gateway,
    *,
    client_ip: str = "127.0.0.1",
) -> tuple[PaymentAttempt, str, Optional[datetime]]:
    """Create a signed sandbox attempt; enforce single-pending-attempt rule."""
    order = uow.orders.get_with_lock(order_id)
    if order is None or order.customer_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy đơn hàng", 404)

    payment = uow.payments.get_by_order_id(order.id)
    if payment is None or payment.method != PaymentMethod.SANDBOX.value:
        raise business_error("UNPROCESSABLE", "Đơn không dùng thanh toán sandbox", 422)
    if order.status != OrderStatus.PENDING_PAYMENT.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn không ở trạng thái chờ thanh toán", 409)
    if order.payment_deadline_at is not None and utcnow() > ensure_utc(order.payment_deadline_at):
        raise business_error("ORDER_PAYMENT_EXPIRED", "Đơn đã hết hạn thanh toán", 409)
    if payment.status == PaymentStatus.PAID.value:
        raise business_error("INVALID_ORDER_TRANSITION", "Đã thanh toán, không cần thử lại", 409)
    if payment.requires_review:
        raise business_error("PAYMENT_ATTEMPT_PENDING", "Giao dịch đang được đối soát, vui lòng kiểm tra lại sau", 409)

    existing_pending = uow.payments.get_pending_attempt(payment.id)
    provider = gateway.attempt_provider if isinstance(gateway, vnpay.SimulatedGateway) else "VNPAY"
    if existing_pending is not None:
        if existing_pending.provider != provider:
            raise business_error("PAYMENT_ATTEMPT_PENDING", "Giao dịch đang chờ tại cổng thanh toán ban đầu", 409)
        if not existing_pending.create_date_gmt7:
            existing_pending.create_date_gmt7 = format_vn_datetime(existing_pending.created_at)
            uow.commit()
        url = gateway.create_payment_url(
            order=order,
            payment=payment,
            attempt=existing_pending,
            amount_vnd=payment.amount_vnd,
            client_ip=client_ip,
        )
        return existing_pending, url, order.payment_deadline_at

    now = utcnow()
    attempt = PaymentAttempt(
        payment_id=payment.id,
        provider=provider,
        merchant_txn_ref=txn_ref(),
        amount_vnd=payment.amount_vnd,
        status=AttemptStatus.PENDING.value,
        create_date_gmt7=format_vn_datetime(now),
    )
    uow.payments.add_attempt(attempt)
    uow.flush()
    url = gateway.create_payment_url(
        order=order,
        payment=payment,
        attempt=attempt,
        amount_vnd=payment.amount_vnd,
        client_ip=client_ip,
    )
    uow.commit()
    return attempt, url, order.payment_deadline_at


def complete_simulated_attempt(
    uow: UnitOfWorkProtocol, user: User, order_id: str, attempt_id: str,
    outcome: str, gateway: vnpay.SimulatedGateway,
) -> None:
    order = uow.orders.get_with_lock(order_id)
    if order is None or order.customer_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy đơn hàng", 404)

    payment = uow.payments.get_by_order_id(order.id)
    attempt = uow.payments.get_pending_attempt(payment.id) if payment else None
    if attempt is None or attempt.id != attempt_id or attempt.provider != gateway.attempt_provider:
        raise business_error("NOT_FOUND", "Không tìm thấy lượt thanh toán giả lập đang chờ", 404)
    if order.status != OrderStatus.PENDING_PAYMENT.value or payment.requires_review:
        raise business_error("INVALID_ORDER_TRANSITION", "Đơn không thể tiếp tục thanh toán", 409)
    if order.payment_deadline_at and utcnow() >= ensure_utc(order.payment_deadline_at):
        raise business_error("ORDER_PAYMENT_EXPIRED", "Đơn đã hết hạn thanh toán", 409)

    result = process_vnpay_ipn(uow, gateway.signed_result(attempt, outcome), gateway)
    if result["RspCode"] != "00":
        raise business_error("PAYMENT_SIMULATION_FAILED", "Không ghi nhận được kết quả giả lập", 409)


def process_vnpay_ipn(
    uow: UnitOfWorkProtocol,
    params: dict[str, str],
    gateway: Gateway,
) -> dict[str, str]:
    """Verify and apply a VNPAY IPN callback inside an order-locked transaction."""
    ref = params.get("vnp_TxnRef") or ""

    try:
        return _process_vnpay_ipn_inner(uow, params, gateway)
    except Exception as exc:
        uow.rollback()
        logger.exception(
            "Unexpected error while processing VNPAY IPN: %s",
            exc,
            extra={"error_code": "PAYMENT_IPN_EXCEPTION", "details": {"vnp_TxnRef": ref}},
        )
        IPN_TOTAL.labels(rsp_code="99").inc()
        return {"RspCode": "99", "Message": "Unknown error"}


def _process_vnpay_ipn_inner(
    uow: UnitOfWorkProtocol,
    params: dict[str, str],
    gateway: Gateway,
) -> dict[str, str]:
    ref = params.get("vnp_TxnRef") or ""
    amount_str = params.get("vnp_Amount")
    response_code = params.get("vnp_ResponseCode")
    transaction_status = params.get("vnp_TransactionStatus")
    provider_txn_id = params.get("vnp_TransactionNo")

    sig_valid = gateway.verify_ipn(params)
    attempt = uow.payments.find_attempt_by_ref(ref) if ref else None
    _record_event(
        uow,
        attempt_id=attempt.id if attempt else None,
        provider=attempt.provider if attempt else "VNPAY",
        event_type=PaymentEventType.IPN.value,
        txn_ref_val=ref or None,
        provider_txn_id=provider_txn_id,
        response_code=response_code,
        transaction_status=transaction_status,
        payload=dict(params),
        signature_valid=sig_valid,
    )

    if not sig_valid:
        logger.warning(
            "VNPAY IPN checksum verification failed",
            extra={
                "error_code": "PAYMENT_CHECKSUM_INVALID",
                "details": {"vnp_TxnRef": ref},
            },
        )
        uow.commit()
        IPN_TOTAL.labels(rsp_code="97").inc()
        return {"RspCode": "97", "Message": "Invalid checksum"}

    settings = get_settings()
    expected_tmn = (settings.VNPAY_TMN_CODE or "").strip()
    if expected_tmn and not expected_tmn.startswith("YOUR_"):
        if params.get("vnp_TmnCode") != expected_tmn:
            logger.warning(
                "VNPAY IPN TmnCode mismatch",
                extra={
                    "error_code": "PAYMENT_TMN_MISMATCH",
                    "details": {"vnp_TxnRef": ref, "vnp_TmnCode": params.get("vnp_TmnCode")},
                },
            )
            uow.commit()
            IPN_TOTAL.labels(rsp_code="01").inc()
            return {"RspCode": "01", "Message": "Order not found"}

    if attempt is None:
        logger.warning(
            "VNPAY IPN received unknown transaction ref",
            extra={"error_code": "PAYMENT_UNKNOWN_TXN", "details": {"vnp_TxnRef": ref}},
        )
        uow.commit()
        IPN_TOTAL.labels(rsp_code="01").inc()
        return {"RspCode": "01", "Message": "Order not found"}

    payment = uow.payments.get_by_id(attempt.payment_id)
    if payment is None:
        uow.commit()
        IPN_TOTAL.labels(rsp_code="01").inc()
        return {"RspCode": "01", "Message": "Order not found"}

    order = uow.orders.get_with_lock(payment.order_id)
    if order is None:
        uow.commit()
        IPN_TOTAL.labels(rsp_code="01").inc()
        return {"RspCode": "01", "Message": "Order not found"}

    try:
        raw_amount_x100 = int(amount_str)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        logger.warning(
            "VNPAY IPN invalid amount format",
            extra={"error_code": "PAYMENT_INVALID_AMOUNT", "details": {"vnp_TxnRef": ref}},
        )
        uow.commit()
        IPN_TOTAL.labels(rsp_code="04").inc()
        return {"RspCode": "04", "Message": "Invalid amount"}

    if raw_amount_x100 < 0 or raw_amount_x100 != payment.amount_vnd * 100:
        logger.warning(
            "VNPAY IPN amount mismatch",
            extra={
                "error_code": "PAYMENT_AMOUNT_MISMATCH",
                "details": {
                    "vnp_TxnRef": ref,
                    "expected_x100": payment.amount_vnd * 100,
                    "received_x100": raw_amount_x100,
                },
            },
        )
        uow.commit()
        IPN_TOTAL.labels(rsp_code="04").inc()
        return {"RspCode": "04", "Message": "Invalid amount"}

    success = response_code == "00" and transaction_status == "00"
    already_finalised = (
        attempt.status != AttemptStatus.PENDING.value
        or payment.status in (PaymentStatus.PAID.value, PaymentStatus.REFUNDED.value)
    )
    if already_finalised:
        if attempt.status == AttemptStatus.FAILED.value and success:
            payment.requires_review = True
            if provider_txn_id and not attempt.provider_txn_id:
                attempt.provider_txn_id = provider_txn_id
            logger.warning(
                "Late VNPAY IPN success received for FAILED attempt; flagged requires_review",
                extra={
                    "error_code": "PAYMENT_LATE_CALLBACK_REVIEW",
                    "details": {
                        "order_id": order.id,
                        "order_status": order.status,
                        "payment_id": payment.id,
                        "attempt_id": attempt.id,
                        "vnp_TxnRef": ref,
                    },
                },
            )
        uow.commit()
        IPN_TOTAL.labels(rsp_code="02").inc()
        return {"RspCode": "02", "Message": "Order already confirmed"}

    if success:
        attempt.status = AttemptStatus.SUCCESS.value
        attempt.provider_txn_id = provider_txn_id
        attempt.response_code = response_code
        attempt.verified_at = utcnow()

        if is_terminal(order.status):
            payment.requires_review = True
            logger.warning(
                "Late VNPAY IPN success received for terminal order; flagged requires_review",
                extra={
                    "error_code": "PAYMENT_LATE_CALLBACK_REVIEW",
                    "details": {"order_id": order.id, "order_status": order.status, "vnp_TxnRef": ref},
                },
            )
        else:
            payment.status = PaymentStatus.PAID.value
            payment.paid_at = utcnow()
            payment.requires_review = False
            if order.status == OrderStatus.PENDING_PAYMENT.value:
                order.status = OrderStatus.PENDING_FULFILLMENT.value
            _enqueue_paid_email_for_order(uow, order)
    else:
        attempt.status = AttemptStatus.FAILED.value
        attempt.provider_txn_id = provider_txn_id
        attempt.response_code = response_code or transaction_status

    uow.commit()
    IPN_TOTAL.labels(rsp_code="00").inc()
    return {"RspCode": "00", "Message": "Confirm Success"}


def process_vnpay_return(uow: UnitOfWorkProtocol, params: dict[str, str]) -> dict[str, str]:
    """Link a verified browser return to its order without updating payment state."""
    ref = params.get("vnp_TxnRef", "")
    result = {"txn": ref} if ref else {}
    if not ref:
        return result
    try:
        gateway = vnpay.get_gateway()
    except vnpay.GatewayConfigurationError:
        return result
    if not gateway.verify_ipn(params):
        return result
    attempt = uow.payments.find_attempt_by_ref(ref)
    payment = uow.payments.get_by_id(attempt.payment_id) if attempt else None
    if payment is not None:
        result["order"] = payment.order_id
    return result


def _record_querydr_if_present(
    uow: UnitOfWorkProtocol, gateway: Gateway, attempt: PaymentAttempt
) -> None:
    evt = getattr(gateway, "last_querydr_event", None)
    if isinstance(evt, dict):
        _record_event(
            uow,
            attempt_id=attempt.id,
            provider=attempt.provider,
            event_type=PaymentEventType.QUERYDR.value,
            txn_ref_val=evt.get("txn_ref") or attempt.merchant_txn_ref,
            provider_txn_id=evt.get("provider_txn_id"),
            response_code=evt.get("response_code"),
            transaction_status=evt.get("transaction_status"),
            payload=evt.get("payload") or {},
            signature_valid=bool(evt.get("signature_valid", False)),
        )


def _reconcile_payment_attempts(
    uow: UnitOfWorkProtocol,
    order: Order,
    payment: Payment,
    gateway: Optional[Gateway],
    current_time: datetime,
) -> tuple[bool, bool]:
    """Check attempts via QueryDR.

    Returns (paid_now, has_ambiguous_or_success).
    """
    attempts = list(uow.payments.list_attempts(payment.id))
    paid_now = False
    ambiguous = False

    for attempt in attempts:
        if attempt.status == AttemptStatus.SUCCESS.value:
            payment.requires_review = True
            uow.flush()
            ambiguous = True
            break
        if attempt.status == AttemptStatus.PENDING.value:
            gw_state = gateway.check_gateway_attempt(attempt) if gateway is not None else None
            if gateway is not None:
                _record_querydr_if_present(uow, gateway, attempt)
            if gw_state == "SUCCESS":
                attempt.status = AttemptStatus.SUCCESS.value
                attempt.response_code = "00"
                attempt.verified_at = current_time
                evt = getattr(gateway, "last_querydr_event", None)
                if isinstance(evt, dict) and evt.get("provider_txn_id"):
                    attempt.provider_txn_id = evt["provider_txn_id"]
                if not is_terminal(order.status):
                    payment.status = PaymentStatus.PAID.value
                    payment.paid_at = current_time
                    payment.requires_review = False
                    if order.status == OrderStatus.PENDING_PAYMENT.value:
                        order.status = OrderStatus.PENDING_FULFILLMENT.value
                    _enqueue_paid_email_for_order(uow, order)
                    paid_now = True
                else:
                    payment.requires_review = True
                uow.flush()
                ambiguous = True
                break
            if gw_state == "FAILED":
                attempt.status = AttemptStatus.FAILED.value
                evt = getattr(gateway, "last_querydr_event", None)
                if isinstance(evt, dict) and evt.get("transaction_status"):
                    attempt.response_code = str(evt.get("transaction_status"))
                elif not attempt.response_code:
                    attempt.response_code = "02"
                uow.flush()
                continue

            # gw_state is None or "PENDING"
            payment.requires_review = True
            uow.flush()
            ambiguous = True
            logger.warning(
                "Sandbox order reconciliation flagged requires_review",
                extra={
                    "error_code": "PAYMENT_RECONCILIATION_AMBIGUOUS",
                    "details": {"order_id": order.id, "gw_state": gw_state},
                },
            )
            break

    return paid_now, ambiguous


def cancel_overdue_sandbox_orders(
    uow_or_session: Union[UnitOfWorkProtocol, Any],
    now: Optional[datetime] = None,
) -> int:
    """Reconcile expired PENDING_PAYMENT orders and requires_review payments (docs/07 §6, P1.3).

    Accepts either a UnitOfWork (production job) or a Session (tests using session_scope).
    """
    uow, should_commit = as_uow(uow_or_session)
    current_time = ensure_utc(now) or utcnow()
    try:
        gateway = vnpay.get_gateway()
    except vnpay.GatewayConfigurationError:
        gateway = None

    cancelled = 0
    processed_order_ids: set[str] = set()

    candidates = uow.orders.list_overdue_sandbox(current_time)
    for candidate in candidates:
        order = uow.orders.get_with_lock(candidate.id)
        if order is None or order.status != OrderStatus.PENDING_PAYMENT.value:
            continue
        processed_order_ids.add(order.id)
        payment = uow.payments.get_by_order_id(order.id)
        if payment is None or payment.status != PaymentStatus.UNPAID.value:
            continue

        _, ambiguous = _reconcile_payment_attempts(uow, order, payment, gateway, current_time)
        if ambiguous:
            continue

        payment.requires_review = False
        cancel_and_release_order(
            uow,
            order,
            reason="Quá hạn thanh toán VNPAY",
            now=current_time,
            email_kind="ORDER_PAYMENT_EXPIRED",
        )
        cancelled += 1

    # Also reconcile any payments flagged requires_review that still have PENDING attempts.
    review_payments = uow.payments.list_requires_review_with_pending_attempts()
    for rev_pay in review_payments:
        if rev_pay.order_id in processed_order_ids:
            continue
        order = uow.orders.get_with_lock(rev_pay.order_id)
        if order is None:
            continue
        payment = uow.payments.get_with_lock(rev_pay.id)
        if payment is None or not payment.requires_review:
            continue

        _, ambiguous = _reconcile_payment_attempts(uow, order, payment, gateway, current_time)
        if ambiguous:
            continue

        # All pending attempts resolved as FAILED.
        deadline = ensure_utc(order.payment_deadline_at)
        if (
            order.status == OrderStatus.PENDING_PAYMENT.value
            and payment.status == PaymentStatus.UNPAID.value
            and deadline is not None
            and deadline <= current_time
        ):
            payment.requires_review = False
            cancel_and_release_order(
                uow,
                order,
                reason="Quá hạn thanh toán VNPAY",
                now=current_time,
                email_kind="ORDER_PAYMENT_EXPIRED",
            )
            cancelled += 1
        elif payment.status == PaymentStatus.UNPAID.value:
            payment.requires_review = False

    if should_commit:
        uow.commit()
    else:
        uow.flush()
    return cancelled


def list_review_payments(
    uow: UnitOfWorkProtocol,
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict[str, Any]], int]:
    """Return paginated requires_review payments with order, attempts, and events."""
    payments, total = uow.payments.list_requires_review(page=page, page_size=page_size)
    result: list[dict[str, Any]] = []
    for pay in payments:
        order = uow.orders.get_by_id(pay.order_id)
        if order is None:
            continue
        attempts = list(uow.payments.list_attempts(pay.id))
        events = list(uow.payments.list_events_for_payment(pay.id))
        result.append(
            {
                "order": order,
                "payment": pay,
                "attempts": attempts,
                "events": events,
            }
        )
    return result, total


def resolve_review_payment(
    uow: UnitOfWorkProtocol,
    admin: User,
    payment_id: str,
    action: str,
    note: str,
) -> dict[str, Any]:
    """Resolve a flagged requires_review payment with transition guards and audit log."""
    note_clean = (note or "").strip()
    if len(note_clean) < 10:
        raise business_error("VALIDATION_ERROR", "Ghi chú xử lý phải có ít nhất 10 ký tự", 422)

    payment = uow.payments.get_with_lock(payment_id)
    if payment is None:
        raise business_error("NOT_FOUND", "Không tìm thấy thông tin thanh toán", 404)
    order = uow.orders.get_with_lock(payment.order_id)
    if order is None:
        raise business_error("NOT_FOUND", "Không tìm thấy đơn hàng", 404)
    if not payment.requires_review:
        raise business_error(
            "INVALID_ORDER_TRANSITION",
            "Thanh toán này không nằm trong hàng đợi cần kiểm tra",
            409,
        )

    before = {
        "order_status": order.status,
        "payment_status": payment.status,
        "requires_review": payment.requires_review,
    }
    now = utcnow()
    attempts = list(uow.payments.list_attempts(payment.id))

    if action == ReviewResolutionAction.CONFIRM_PAID.value:
        if is_terminal(order.status) or payment.status == PaymentStatus.REFUNDED.value:
            raise business_error(
                "INVALID_ORDER_TRANSITION",
                "Không thể xác nhận đã thu tiền cho đơn đã hủy/hoàn tất",
                409,
            )
        if payment.status == PaymentStatus.UNPAID.value:
            payment.status = PaymentStatus.PAID.value
            payment.paid_at = now
            _enqueue_paid_email_for_order(uow, order)
        if order.status == OrderStatus.PENDING_PAYMENT.value:
            order.status = OrderStatus.PENDING_FULFILLMENT.value
        for att in attempts:
            if att.status == AttemptStatus.PENDING.value:
                att.status = AttemptStatus.SUCCESS.value
                att.verified_at = now
                att.response_code = att.response_code or "00"
        payment.requires_review = False

    elif action == ReviewResolutionAction.CANCEL_AND_REFUND.value:
        if order.status == OrderStatus.COMPLETED.value:
            raise business_error(
                "INVALID_ORDER_TRANSITION",
                "Đơn đã hoàn tất không thể hủy qua hàng đợi review",
                409,
            )
        if order.status != OrderStatus.CANCELLED.value:
            cancel_and_release_order(
                uow,
                order,
                reason=f"Admin hủy & hoàn tiền: {note_clean}",
                refund_note=note_clean,
                now=now,
            )
        payment.status = PaymentStatus.REFUNDED.value
        payment.refunded_at = payment.refunded_at or now
        payment.refund_note = note_clean
        for att in attempts:
            if att.status == AttemptStatus.PENDING.value:
                att.status = AttemptStatus.FAILED.value
                att.response_code = att.response_code or "ADMIN_CANCELLED"
        payment.requires_review = False

    elif action == ReviewResolutionAction.MARK_FAILED.value:
        if payment.status != PaymentStatus.UNPAID.value:
            raise business_error(
                "INVALID_ORDER_TRANSITION",
                "Chỉ có thể đánh dấu thất bại cho thanh toán chưa thu tiền",
                409,
            )
        for att in attempts:
            if att.status == AttemptStatus.PENDING.value:
                att.status = AttemptStatus.FAILED.value
                att.response_code = att.response_code or "ADMIN_MARKED_FAILED"
        deadline = ensure_utc(order.payment_deadline_at)
        if (
            order.status == OrderStatus.PENDING_PAYMENT.value
            and deadline is not None
            and deadline <= now
        ):
            cancel_and_release_order(
                uow,
                order,
                reason=f"Thanh toán thất bại (Admin): {note_clean}",
                now=now,
            )
        payment.requires_review = False
    else:
        raise business_error("VALIDATION_ERROR", "Hành động xử lý không hợp lệ", 422)

    after = {
        "order_status": order.status,
        "payment_status": payment.status,
        "requires_review": payment.requires_review,
        "action": action,
        "note": note_clean,
    }
    audit(uow, admin, f"PAYMENT_REVIEW_{action}", ("Payment", payment.id), before, after)
    uow.commit()

    hydrated_order = uow.orders.get_by_id(order.id) or order
    refreshed_attempts = list(uow.payments.list_attempts(payment.id))
    events = list(uow.payments.list_events_for_payment(payment.id))
    return {
        "order": hydrated_order,
        "payment": payment,
        "attempts": refreshed_attempts,
        "events": events,
    }
