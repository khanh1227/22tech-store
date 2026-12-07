"""Transactional outbox service & Vietnamese email templates (plain text + HTML)."""
from __future__ import annotations

from datetime import datetime, timedelta
import html
import json
import logging
from typing import Any, Optional, Union

from app.core.config import get_settings
from app.core.enums import OutboxStatus, Role, UserStatus
from app.core.time import ensure_utc, utcnow
from app.domain.shipping import build_tracking_url
from app.integrations.email import EmailPayload, EmailSender, get_email_sender
from app.models import Inventory, Order, OutboxMessage, ProductVariant, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.repositories.uow import SqlAlchemyUnitOfWork, as_uow

logger = logging.getLogger("httt01.outbox")
_MAX_ATTEMPTS = 8


def _wrap_html(title: str, paragraphs: list[str], *, cta_label: Optional[str] = None, cta_url: Optional[str] = None) -> str:
    body_parts = "".join(f"<p style='margin:0 0 12px'>{html.escape(p)}</p>" for p in paragraphs)
    cta_html = ""
    if cta_label and cta_url:
        safe_url = html.escape(cta_url, quote=True)
        cta_html = (
            f"<p style='margin:16px 0'>"
            f"<a href='{safe_url}' style='background:#2563eb;color:#fff;padding:10px 18px;"
            f"border-radius:6px;text-decoration:none;display:inline-block'>{html.escape(cta_label)}</a></p>"
        )
    return (
        "<!doctype html><html lang='vi'><body style='font-family:sans-serif;color:#0f172a;line-height:1.5'>"
        f"<div style='max-width:560px;margin:0 auto;padding:20px;border:1px solid #e2e8f0;border-radius:8px'>"
        f"<h2 style='margin:0 0 16px;color:#1e293b'>{html.escape(title)}</h2>"
        f"{body_parts}{cta_html}"
        "<hr style='border:none;border-top:1px solid #e2e8f0;margin:20px 0'/>"
        "<p style='font-size:12px;color:#64748b;margin:0'>22Tech — Cửa hàng thiết bị công nghệ</p>"
        "</div></body></html>"
    )


def _order_link(order: Order) -> str:
    base = get_settings().FRONTEND_BASE_URL.rstrip("/")
    return f"{base}/orders/{order.id}"


def enqueue_email(
    uow: UnitOfWorkProtocol,
    *,
    kind: str,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    extra_payload: Optional[dict[str, Any]] = None,
) -> OutboxMessage:
    payload: dict[str, Any] = {
        "to_email": to_email,
        "subject": subject,
        "body_text": body_text,
    }
    if body_html:
        payload["body_html"] = body_html
    if extra_payload:
        payload.update(extra_payload)
    msg = OutboxMessage(
        kind=kind,
        payload_json=json.dumps(payload, ensure_ascii=False),
        status=OutboxStatus.PENDING.value,
        attempts=0,
        next_attempt_at=utcnow(),
    )
    return uow.outbox.add(msg)


def enqueue_verify_email(uow: UnitOfWorkProtocol, user: User, raw_token: str) -> OutboxMessage:
    base = get_settings().FRONTEND_BASE_URL.rstrip("/")
    link = f"{base}/verify-email?token={raw_token}"
    paragraphs = [
        f"Xin chào {user.full_name},",
        "Vui lòng mở liên kết dưới đây để xác minh địa chỉ email cho tài khoản 22Tech:",
        link,
        "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email này.",
    ]
    return enqueue_email(
        uow,
        kind="VERIFY_EMAIL",
        to_email=user.email,
        subject="22Tech — Xác minh địa chỉ email của bạn",
        body_text="\n\n".join(paragraphs),
        body_html=_wrap_html("Xác minh email tài khoản 22Tech", paragraphs[:2] + paragraphs[3:], cta_label="Xác minh email", cta_url=link),
    )


def enqueue_reset_password_email(uow: UnitOfWorkProtocol, user: User, raw_token: str) -> OutboxMessage:
    base = get_settings().FRONTEND_BASE_URL.rstrip("/")
    link = f"{base}/reset-password?token={raw_token}"
    paragraphs = [
        f"Xin chào {user.full_name},",
        "Liên kết đặt lại mật khẩu (hiệu lực 30 phút):",
        link,
        "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.",
    ]
    return enqueue_email(
        uow,
        kind="RESET_PASSWORD",
        to_email=user.email,
        subject="22Tech — Đặt lại mật khẩu",
        body_text="\n\n".join(paragraphs),
        body_html=_wrap_html("Đặt lại mật khẩu 22Tech", paragraphs[:2] + paragraphs[3:], cta_label="Đặt lại mật khẩu", cta_url=link),
    )


def _enqueue_order_email(
    uow: UnitOfWorkProtocol,
    user: User,
    order: Order,
    *,
    kind: str,
    subject: str,
    heading: str,
    detail_lines: list[str],
) -> OutboxMessage:
    link = _order_link(order)
    paragraphs = [f"Xin chào {user.full_name},", *detail_lines, f"Xem chi tiết đơn hàng tại: {link}"]
    return enqueue_email(
        uow,
        kind=kind,
        to_email=user.email,
        subject=subject,
        body_text="\n\n".join(paragraphs),
        body_html=_wrap_html(heading, [f"Xin chào {user.full_name},", *detail_lines], cta_label="Xem đơn hàng", cta_url=link),
        extra_payload={"order_id": order.id, "order_code": order.order_code},
    )


def enqueue_order_placed_email(uow: UnitOfWorkProtocol, user: User, order: Order) -> OutboxMessage:
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_PLACED",
        subject=f"22Tech — Xác nhận đã đặt đơn {order.order_code}",
        heading=f"Đặt hàng thành công: {order.order_code}",
        detail_lines=[
            f"Đơn hàng {order.order_code} của bạn đã được tạo thành công.",
            f"Tổng tiền: {order.total_amount_vnd:,} VND. Trạng thái hiện tại: {order.status}.",
        ],
    )


def enqueue_order_paid_email(uow: UnitOfWorkProtocol, user: User, order: Order) -> OutboxMessage:
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_PAID",
        subject=f"22Tech — Thanh toán thành công đơn {order.order_code}",
        heading=f"Đã nhận thanh toán đơn {order.order_code}",
        detail_lines=[
            f"Thanh toán cho đơn hàng {order.order_code} ({order.total_amount_vnd:,} VND) đã được xác nhận thành công.",
            "Cửa hàng sẽ xử lý đơn hàng của bạn trong thời gian sớm nhất.",
        ],
    )


def enqueue_order_ready_email(uow: UnitOfWorkProtocol, user: User, order: Order) -> OutboxMessage:
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_READY_FOR_PICKUP",
        subject=f"22Tech — Đơn {order.order_code} đã sẵn sàng nhận tại cửa hàng",
        heading=f"Đơn {order.order_code} sẵn sàng nhận hàng",
        detail_lines=[
            f"Đơn hàng nhận tại cửa hàng {order.order_code} đã được chuẩn bị xong và sẵn sàng để bạn đến nhận.",
            f"Tổng thanh toán: {order.total_amount_vnd:,} VND.",
        ],
    )


def enqueue_order_dispatched_email(uow: UnitOfWorkProtocol, user: User, order: Order) -> OutboxMessage:
    lines = [
        f"Đơn hàng {order.order_code} đã được bàn giao cho đơn vị vận chuyển.",
        f"Tổng tiền: {order.total_amount_vnd:,} VND.",
    ]
    carrier = getattr(order, "carrier", None)
    tracking_code = getattr(order, "tracking_code", None)
    if carrier or tracking_code:
        lines.append(f"Đơn vị vận chuyển: {carrier or '—'} | Mã vận đơn: {tracking_code or '—'}.")
    tracking_url = build_tracking_url(carrier, tracking_code)
    if tracking_url:
        lines.append(f"Tra cứu hành trình: {tracking_url}")
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_DISPATCHED",
        subject=f"22Tech — Đơn {order.order_code} đang được giao đến bạn",
        heading=f"Đơn {order.order_code} đang giao hàng",
        detail_lines=lines,
    )


def enqueue_order_completed_email(uow: UnitOfWorkProtocol, user: User, order: Order) -> OutboxMessage:
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_COMPLETED",
        subject=f"22Tech — Đơn {order.order_code} đã hoàn tất",
        heading="Cảm ơn bạn đã mua sắm tại 22Tech",
        detail_lines=[
            f"Đơn hàng {order.order_code} ({order.total_amount_vnd:,} VND) đã được hoàn tất.",
            "Cảm ơn bạn đã tin tưởng 22Tech!",
        ],
    )


def enqueue_order_cancelled_email(
    uow: UnitOfWorkProtocol, user: User, order: Order, reason: Optional[str] = None
) -> OutboxMessage:
    reason_text = reason or order.cancel_reason or "Theo yêu cầu / quá trình xử lý"
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_CANCELLED",
        subject=f"22Tech — Đơn {order.order_code} đã bị hủy",
        heading=f"Đơn {order.order_code} đã hủy",
        detail_lines=[
            f"Đơn hàng {order.order_code} đã được hủy.",
            f"Lý do: {reason_text}.",
        ],
    )


def enqueue_order_payment_expired_email(
    uow: UnitOfWorkProtocol, user: User, order: Order, reason: Optional[str] = None
) -> OutboxMessage:
    reason_text = reason or order.cancel_reason or "Quá thời hạn thanh toán trực tuyến"
    return _enqueue_order_email(
        uow,
        user,
        order,
        kind="ORDER_PAYMENT_EXPIRED",
        subject=f"22Tech — Đơn {order.order_code} đã hết hạn thanh toán",
        heading=f"Đơn {order.order_code} hết hạn thanh toán",
        detail_lines=[
            f"Đơn hàng {order.order_code} đã tự động hủy do hết hạn thanh toán.",
            f"Chi tiết: {reason_text}.",
        ],
    )


def enqueue_low_stock_alert_if_needed(
    uow: UnitOfWorkProtocol,
    *,
    variant: ProductVariant,
    inv: Inventory,
    product_name: Optional[str] = None,
) -> Optional[OutboxMessage]:
    """Enqueue a single LOW_STOCK alert to active ADMIN users, deduplicated per variant per 24h."""
    settings = get_settings()
    threshold = (
        variant.low_stock_threshold
        if getattr(variant, "low_stock_threshold", None) is not None
        else settings.LOW_STOCK_DEFAULT
    )
    available = max(0, int(inv.on_hand_qty or 0) - int(inv.held_qty or 0))
    if available >= int(threshold):
        return None

    since = utcnow() - timedelta(hours=24)
    if uow.outbox.has_recent_low_stock(variant.id, since):
        return None

    admins, _ = uow.users.list_paginated(
        role=Role.ADMIN.value,
        status=UserStatus.ACTIVE.value,
        page=1,
        page_size=50,
    )
    admin_emails = [a.email for a in admins if a.email]
    if not admin_emails:
        return None

    base = settings.FRONTEND_BASE_URL.rstrip("/")
    inv_link = f"{base}/staff/inventory"
    label = f"{product_name} — {variant.variant_name}" if product_name else variant.variant_name
    paragraphs = [
        f"Cảnh báo tồn kho thấp cho biến thể {variant.sku} ({label}).",
        f"Số lượng khả dụng hiện tại: {available} (ngưỡng cảnh báo: {threshold}, tồn vật lý: {inv.on_hand_qty}, đang giữ: {inv.held_qty}).",
        f"Kiểm tra tồn kho tại: {inv_link}",
    ]
    return enqueue_email(
        uow,
        kind="LOW_STOCK",
        to_email=", ".join(admin_emails),
        subject=f"22Tech [Cảnh báo tồn thấp] {variant.sku} chỉ còn {available}",
        body_text="\n\n".join(paragraphs),
        body_html=_wrap_html(
            f"Cảnh báo tồn kho thấp: {variant.sku}",
            paragraphs[:2],
            cta_label="Mở màn hình tồn kho",
            cta_url=inv_link,
        ),
        extra_payload={
            "variant_id": variant.id,
            "sku": variant.sku,
            "available_qty": available,
            "threshold": int(threshold),
        },
    )


def dispatch_pending_outbox(
    uow_or_session: Optional[Union[UnitOfWorkProtocol, Any]] = None,
    *,
    sender: Optional[EmailSender] = None,
    now: Optional[datetime] = None,
) -> int:
    """Send due PENDING outbox messages with exponential backoff up to 8 attempts."""
    if uow_or_session is None:
        with SqlAlchemyUnitOfWork() as owned_uow:
            return dispatch_pending_outbox(owned_uow, sender=sender, now=now)

    uow, should_commit = as_uow(uow_or_session)
    current_time = ensure_utc(now) or utcnow()
    active_sender = sender or get_email_sender()
    sent_count = 0

    due = list(uow.outbox.list_due(current_time, limit=50))
    for msg in due:
        try:
            data = json.loads(msg.payload_json)
            active_sender.send(
                EmailPayload(
                    to_email=str(data["to_email"]),
                    subject=str(data["subject"]),
                    body_text=str(data["body_text"]),
                    body_html=data.get("body_html"),
                )
            )
            msg.status = OutboxStatus.SENT.value
            msg.sent_at = current_time
            msg.last_error = None
            sent_count += 1
        except Exception as exc:
            msg.attempts = (msg.attempts or 0) + 1
            msg.last_error = str(exc)[:1000]
            if msg.attempts >= _MAX_ATTEMPTS:
                msg.status = OutboxStatus.FAILED.value
            else:
                delay_seconds = min(3600, 30 * (2 ** (msg.attempts - 1)))
                msg.next_attempt_at = current_time + timedelta(seconds=delay_seconds)
            logger.warning("Outbox dispatch failed for %s (attempt %s): %s", msg.id, msg.attempts, exc)

    if should_commit:
        uow.commit()
    else:
        uow.flush()
    return sent_count
