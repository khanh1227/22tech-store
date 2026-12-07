"""Pure domain policy helpers: fulfillment/payment matrix, state rules, codes, math.

Strictly free of database/framework imports so business rules are trivially unit-testable.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Tuple

from app.core.enums import (
    Fulfillment,
    OrderStatus,
    PaymentMethod,
    TERMINAL_ORDER_STATUSES,
)

# Matrix: which payment methods are allowed for which fulfillment (docs/01 §2,
# docs/05 §4, docs/07 §2):
#   DELIVERY -> SANDBOX, COD
#   PICKUP   -> SANDBOX, STORE
FULFILLMENT_PAYMENT_MATRIX: dict[str, Tuple[str, ...]] = {
    Fulfillment.DELIVERY.value: (PaymentMethod.SANDBOX.value, PaymentMethod.COD.value),
    Fulfillment.PICKUP.value: (PaymentMethod.SANDBOX.value, PaymentMethod.STORE.value),
}

CUSTOMER_CANCELLABLE_STATUSES: frozenset[str] = frozenset(
    {
        OrderStatus.PENDING_PAYMENT.value,
        OrderStatus.PENDING_FULFILLMENT.value,
        OrderStatus.READY_FOR_PICKUP.value,
    }
)


def is_combo_allowed(fulfillment: str, payment_method: str) -> bool:
    allowed = FULFILLMENT_PAYMENT_MATRIX.get(fulfillment)
    return allowed is not None and payment_method in allowed


@dataclass(frozen=True)
class MethodComboResult:
    allowed: bool
    reason: str


def check_combo(fulfillment: str, payment_method: str) -> MethodComboResult:
    if fulfillment not in FULFILLMENT_PAYMENT_MATRIX:
        return MethodComboResult(False, "INVALID_FULFILLMENT")
    if payment_method not in FULFILLMENT_PAYMENT_MATRIX[fulfillment]:
        return MethodComboResult(False, "INVALID_FULFILLMENT_PAYMENT_COMBO")
    return MethodComboResult(True, "OK")


def initial_order_status_for(fulfillment: str, payment_method: str) -> OrderStatus:
    """Checkout status before gateway/fulfillment.

    SANDBOX always PENDING_PAYMENT; COD/STORE start PENDING_FULFILLMENT (docs/07 §3).
    """
    if payment_method == PaymentMethod.SANDBOX.value:
        return OrderStatus.PENDING_PAYMENT
    return OrderStatus.PENDING_FULFILLMENT


def next_action_for(fulfillment: str, payment_method: str) -> str:
    if payment_method == PaymentMethod.SANDBOX.value:
        return "PAY_ONLINE"
    return "AWAIT_FULFILLMENT"


def can_customer_cancel(status: str) -> bool:
    return status in CUSTOMER_CANCELLABLE_STATUSES


def order_code() -> str:
    return "OD-" + uuid.uuid4().hex[:12].upper()


def counter_order_code() -> str:
    return "CO-" + uuid.uuid4().hex[:12].upper()


def receipt_code() -> str:
    return "RC-" + uuid.uuid4().hex[:12].upper()


def txn_ref() -> str:
    return "TXN" + uuid.uuid4().hex[:20].upper()


def compute_subtotal(items: list[tuple[int, int]]) -> int:
    """items: list of (quantity, unit_price_vnd). Always int VND, no float."""
    return sum(qty * price for qty, price in items)


def is_terminal(status: str) -> bool:
    return status in {s.value for s in TERMINAL_ORDER_STATUSES}


def pickup_deadline_from_ready(ready_at: datetime, hours: int) -> datetime:
    return ready_at + timedelta(hours=hours)


from app.domain.shipping import (  # noqa: E402, F401
    CARRIER_TRACKING_TEMPLATES,
    ShippingQuoteResult,
    ShippingRuleSpec,
    build_tracking_url,
    calculate_shipping_fee,
    normalize_province_code,
    select_shipping_rule,
)
