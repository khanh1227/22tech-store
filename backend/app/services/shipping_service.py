"""Shipping rule CRUD and cart shipping fee quoting service."""
from __future__ import annotations

from typing import Optional, Sequence

from app.core.enums import Fulfillment
from app.core.errors import business_error
from app.domain.shipping import (
    ShippingQuoteResult,
    ShippingRuleSpec,
    calculate_shipping_fee,
    normalize_province_code,
)
from app.models import ShippingRule, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit
from app.services.cart_service import get_cart_summary, select_cart_items


def _to_rule_spec(rule: ShippingRule) -> ShippingRuleSpec:
    return ShippingRuleSpec(
        id=rule.id,
        name=rule.name,
        province_code=rule.province_code,
        base_fee_vnd=int(rule.base_fee_vnd or 0),
        free_threshold_vnd=(
            int(rule.free_threshold_vnd) if rule.free_threshold_vnd is not None else None
        ),
        per_item_fee_vnd=int(rule.per_item_fee_vnd or 0),
        active=bool(rule.active),
        priority=int(rule.priority or 0),
    )


def compute_shipping_quote(
    uow: UnitOfWorkProtocol,
    *,
    fulfillment: str,
    province_code: Optional[str],
    subtotal_vnd: int,
    item_count: int,
) -> ShippingQuoteResult:
    rules = [_to_rule_spec(r) for r in uow.shipping_rules.list_active()]
    return calculate_shipping_fee(
        rules,
        fulfillment=fulfillment,
        province_code=province_code,
        subtotal_vnd=subtotal_vnd,
        item_count=item_count,
    )


def quote_cart_shipping(
    uow: UnitOfWorkProtocol,
    user: User,
    *,
    address_id: Optional[str] = None,
    fulfillment: str = Fulfillment.DELIVERY.value,
    cart_item_ids: Optional[Sequence[str]] = None,
) -> dict:
    province_code: Optional[str] = None
    if address_id:
        address = uow.addresses.get_by_id(address_id)
        if address is None or address.user_id != user.id:
            raise business_error("RESOURCE_NOT_OWNED", "Địa chỉ không hợp lệ", 404)
        province_code = normalize_province_code(getattr(address, "province_code", None))

    cart = get_cart_summary(uow, user)
    selected_items, _ = select_cart_items(
        cart["items"],
        cart_item_ids,
        get_id=lambda it: it["id"],
        empty_selection_message="Vui lòng chọn ít nhất một sản phẩm để tính phí vận chuyển",
    )
    subtotal = sum(it["line_total_vnd"] for it in selected_items)
    item_count = sum(item["quantity"] for item in selected_items)

    quote = compute_shipping_quote(
        uow,
        fulfillment=fulfillment,
        province_code=province_code,
        subtotal_vnd=subtotal,
        item_count=item_count,
    )
    return {
        "fee_vnd": quote.fee_vnd,
        "subtotal_vnd": subtotal,
        "total_vnd": subtotal + quote.fee_vnd,
        "rule_id": quote.rule_id,
        "rule_name": quote.rule_name,
        "free_threshold_vnd": quote.free_threshold_vnd,
        "waived_free_shipping": quote.waived_free_shipping,
        "province_code": province_code,
    }


def list_shipping_rules(
    uow: UnitOfWorkProtocol,
    *,
    active_only: Optional[bool] = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[ShippingRule], int]:
    items, total = uow.shipping_rules.list_paginated(
        active_only=active_only, page=page, page_size=page_size
    )
    return list(items), total


def create_shipping_rule(
    uow: UnitOfWorkProtocol,
    *,
    name: str,
    province_code: Optional[str],
    base_fee_vnd: int,
    free_threshold_vnd: Optional[int],
    per_item_fee_vnd: int,
    active: bool,
    priority: int,
    actor: Optional[User] = None,
) -> ShippingRule:
    rule = ShippingRule(
        name=name.strip(),
        province_code=normalize_province_code(province_code),
        base_fee_vnd=base_fee_vnd,
        free_threshold_vnd=free_threshold_vnd,
        per_item_fee_vnd=per_item_fee_vnd,
        active=active,
        priority=priority,
        version=1,
    )
    uow.shipping_rules.add(rule)
    uow.flush()
    audit(
        uow,
        actor,
        "SHIPPING_RULE_CREATE",
        ("ShippingRule", rule.id),
        None,
        {
            "name": rule.name,
            "province_code": rule.province_code,
            "base_fee_vnd": rule.base_fee_vnd,
            "free_threshold_vnd": rule.free_threshold_vnd,
            "per_item_fee_vnd": rule.per_item_fee_vnd,
            "active": rule.active,
            "priority": rule.priority,
        },
    )
    uow.commit()
    return rule


def update_shipping_rule(
    uow: UnitOfWorkProtocol,
    rule_id: str,
    *,
    name: Optional[str] = None,
    province_code: Optional[str] = None,
    set_province_code: bool = False,
    base_fee_vnd: Optional[int] = None,
    free_threshold_vnd: Optional[int] = None,
    set_free_threshold: bool = False,
    per_item_fee_vnd: Optional[int] = None,
    active: Optional[bool] = None,
    priority: Optional[int] = None,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> ShippingRule:
    rule = uow.shipping_rules.get_by_id(rule_id)
    if rule is None:
        raise business_error("NOT_FOUND", "Không tìm thấy quy tắc vận chuyển", 404)

    current_version = int(getattr(rule, "version", 1) or 1)
    if expected_version is not None and expected_version != current_version:
        raise _version_conflict(expected_version, current_version)

    before = {
        "name": rule.name,
        "province_code": rule.province_code,
        "base_fee_vnd": rule.base_fee_vnd,
        "free_threshold_vnd": rule.free_threshold_vnd,
        "per_item_fee_vnd": rule.per_item_fee_vnd,
        "active": rule.active,
        "priority": rule.priority,
    }
    if name is not None:
        rule.name = name.strip()
    if set_province_code:
        rule.province_code = normalize_province_code(province_code)
    if base_fee_vnd is not None:
        rule.base_fee_vnd = base_fee_vnd
    if set_free_threshold:
        rule.free_threshold_vnd = free_threshold_vnd
    if per_item_fee_vnd is not None:
        rule.per_item_fee_vnd = per_item_fee_vnd
    if active is not None:
        rule.active = active
    if priority is not None:
        rule.priority = priority

    rule.version = current_version + 1
    after = {
        "name": rule.name,
        "province_code": rule.province_code,
        "base_fee_vnd": rule.base_fee_vnd,
        "free_threshold_vnd": rule.free_threshold_vnd,
        "per_item_fee_vnd": rule.per_item_fee_vnd,
        "active": rule.active,
        "priority": rule.priority,
    }
    if before != after:
        audit(uow, actor, "SHIPPING_RULE_UPDATE", ("ShippingRule", rule.id), before, after)
    uow.commit()
    return rule


def delete_shipping_rule(
    uow: UnitOfWorkProtocol,
    rule_id: str,
    *,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> None:
    rule = uow.shipping_rules.get_by_id(rule_id)
    if rule is None:
        raise business_error("NOT_FOUND", "Không tìm thấy quy tắc vận chuyển", 404)
    if expected_version is not None and expected_version != rule.version:
        raise _version_conflict(expected_version, rule.version)
    snapshot = {
        "name": rule.name,
        "province_code": rule.province_code,
        "base_fee_vnd": rule.base_fee_vnd,
    }
    uow.shipping_rules.delete(rule)
    audit(uow, actor, "SHIPPING_RULE_DELETE", ("ShippingRule", rule_id), snapshot, None)
    uow.commit()


def _version_conflict(expected: Optional[int] = None, current: Optional[int] = None):
    return business_error(
        "VERSION_CONFLICT",
        "Quy tắc vận chuyển đã bị thay đổi bởi phiên khác",
        409,
        {"expected_version": expected, "current_version": current},
    )
