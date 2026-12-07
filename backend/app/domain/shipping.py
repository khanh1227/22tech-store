"""Pure shipping fee & carrier tracking domain helpers (DB-free)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence
from urllib.parse import quote

from app.core.enums import Fulfillment


CARRIER_TRACKING_TEMPLATES: dict[str, str] = {
    "GHN": "https://donhang.ghn.vn/?order_code={tracking_code}",
    "GHTK": "https://i.ghtk.vn/{tracking_code}",
    "VIETTEL_POST": "https://viettelpost.com.vn/tra-cuu-hanh-trinh-don/?id={tracking_code}",
    "VNPOST": "https://vnpost.vn/tra-cuu-hanh-trinh?code={tracking_code}",
    "J&T": "https://jtexpress.vn/vi/tracking?type=track&billcode={tracking_code}",
}


@dataclass(frozen=True)
class ShippingRuleSpec:
    """Immutable shipping rule snapshot passed into pure fee calculation."""

    id: str
    name: str
    province_code: Optional[str]
    base_fee_vnd: int
    free_threshold_vnd: Optional[int]
    per_item_fee_vnd: int
    active: bool
    priority: int


@dataclass(frozen=True)
class ShippingQuoteResult:
    """Pure output of shipping fee calculation."""

    fee_vnd: int
    rule_id: Optional[str]
    rule_name: Optional[str]
    free_threshold_vnd: Optional[int]
    waived_free_shipping: bool


def normalize_province_code(code: Optional[str]) -> Optional[str]:
    """Normalize province code to uppercase trimmed string or None."""
    if code is None:
        return None
    cleaned = code.strip().upper()
    return cleaned or None


def build_tracking_url(carrier: Optional[str], tracking_code: Optional[str]) -> Optional[str]:
    """Build a carrier tracking URL from config map when carrier template exists."""
    if not carrier or not tracking_code:
        return None
    norm_carrier = carrier.strip().upper()
    code_clean = tracking_code.strip()
    if not code_clean:
        return None
    template = CARRIER_TRACKING_TEMPLATES.get(norm_carrier)
    if not template:
        return None
    return template.format(tracking_code=quote(code_clean, safe=""))


def select_shipping_rule(
    rules: Sequence[ShippingRuleSpec],
    province_code: Optional[str],
) -> Optional[ShippingRuleSpec]:
    """Select the highest-priority active rule for province, falling back to default rule."""
    active_rules = [r for r in rules if r.active]
    if not active_rules:
        return None

    norm_province = normalize_province_code(province_code)
    if norm_province is not None:
        province_matches = [
            r for r in active_rules if normalize_province_code(r.province_code) == norm_province
        ]
        if province_matches:
            province_matches.sort(key=lambda r: (-int(r.priority), r.name, r.id))
            return province_matches[0]

    default_matches = [r for r in active_rules if normalize_province_code(r.province_code) is None]
    if default_matches:
        default_matches.sort(key=lambda r: (-int(r.priority), r.name, r.id))
        return default_matches[0]

    return None


def calculate_shipping_fee(
    rules: Sequence[ShippingRuleSpec],
    *,
    fulfillment: str,
    province_code: Optional[str],
    subtotal_vnd: int,
    item_count: int,
) -> ShippingQuoteResult:
    """Compute shipping fee for checkout or cart quote.

    - PICKUP / COUNTER orders always have 0 shipping fee.
    - DELIVERY uses matching province rule -> default rule -> 0 if none.
    - Waived when subtotal_vnd >= free_threshold_vnd.
    """
    if fulfillment != Fulfillment.DELIVERY.value:
        return ShippingQuoteResult(
            fee_vnd=0,
            rule_id=None,
            rule_name=None,
            free_threshold_vnd=None,
            waived_free_shipping=False,
        )

    rule = select_shipping_rule(rules, province_code)
    if rule is None:
        return ShippingQuoteResult(
            fee_vnd=0,
            rule_id=None,
            rule_name=None,
            free_threshold_vnd=None,
            waived_free_shipping=False,
        )

    if rule.free_threshold_vnd is not None and subtotal_vnd >= rule.free_threshold_vnd:
        return ShippingQuoteResult(
            fee_vnd=0,
            rule_id=rule.id,
            rule_name=rule.name,
            free_threshold_vnd=rule.free_threshold_vnd,
            waived_free_shipping=True,
        )

    safe_items = max(0, int(item_count))
    fee = max(0, int(rule.base_fee_vnd) + int(rule.per_item_fee_vnd) * safe_items)
    return ShippingQuoteResult(
        fee_vnd=fee,
        rule_id=rule.id,
        rule_name=rule.name,
        free_threshold_vnd=rule.free_threshold_vnd,
        waived_free_shipping=False,
    )
