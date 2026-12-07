"""Cart application service (docs/05 §4). Cart persists per customer without holding stock."""
from __future__ import annotations

from typing import Callable, Optional, Sequence, TypeVar

from app.core.enums import ItemStatus
from app.core.errors import business_error
from app.domain.stock import available_for
from app.models import Cart, CartItem, User
from app.repositories.interfaces import UnitOfWorkProtocol

T = TypeVar("T")


def select_cart_items(
    items: Sequence[T],
    requested_ids: Optional[Sequence[str]],
    *,
    get_id: Callable[[T], str],
    empty_selection_message: str = "Vui lòng chọn ít nhất một sản phẩm",
) -> tuple[list[T], Optional[list[str]]]:
    """Filter cart items by requested IDs while keeping omitted selection backward-compatible."""
    item_list = list(items)
    if requested_ids is None:
        return item_list, None
    deduped = list(dict.fromkeys(requested_ids))
    if not deduped:
        raise business_error("UNPROCESSABLE", empty_selection_message, 422)
    by_id = {get_id(it): it for it in item_list}
    if any(cid not in by_id for cid in deduped):
        raise business_error(
            "UNPROCESSABLE",
            "Một số sản phẩm đã chọn không còn trong giỏ hàng",
            422,
        )
    return [by_id[cid] for cid in deduped], deduped


def _build_cart_summary(uow: UnitOfWorkProtocol, cart: Cart) -> dict:
    items = list(uow.carts.list_items(cart.id))
    variant_ids = [i.variant_id for i in items]
    variants = uow.variants.get_by_ids(variant_ids)
    invs = uow.inventories.readonly_map(variant_ids)
    held = uow.inventories.held_qty_map(variant_ids)

    out_items: list[dict] = []
    total = 0
    for it in items:
        variant = variants.get(it.variant_id)
        unit_price = variant.price_vnd if variant else 0
        line_total = it.quantity * unit_price
        total += line_total
        inv = invs.get(it.variant_id)
        on_hand = inv.on_hand_qty if inv else 0
        out_items.append(
            {
                "id": it.id,
                "variant_id": it.variant_id,
                "quantity": it.quantity,
                "unit_price_vnd": unit_price,
                "line_total_vnd": line_total,
                "variant_name": variant.variant_name if variant else None,
                "sku": variant.sku if variant else None,
                "available_qty": available_for(on_hand, held.get(it.variant_id, 0)),
            }
        )
    return {"items": out_items, "total_amount_vnd": total}


def get_cart_summary(uow: UnitOfWorkProtocol, user: User) -> dict:
    cart = uow.carts.get_by_user(user.id)
    if cart is None:
        return {"items": [], "total_amount_vnd": 0}
    return _build_cart_summary(uow, cart)


def add_item(uow: UnitOfWorkProtocol, user: User, variant_id: str, quantity: int) -> dict:
    variant = uow.variants.get_by_id(variant_id)
    if variant is None or variant.status != ItemStatus.ACTIVE.value:
        raise business_error("NOT_FOUND", "Biến thể không tồn tại hoặc đã ngừng bán", 404)
    product = uow.products.get_by_id(variant.product_id)
    if product is None or product.status != ItemStatus.ACTIVE.value:
        raise business_error("NOT_FOUND", "Sản phẩm không còn khả dụng", 404)

    cart = uow.carts.get_or_create(user.id)
    item = uow.carts.get_item_by_variant(cart.id, variant_id)
    if item is None:
        uow.carts.add_item(CartItem(cart_id=cart.id, variant_id=variant_id, quantity=quantity))
    else:
        item.quantity = quantity
    uow.commit()
    return _build_cart_summary(uow, cart)


def update_item(uow: UnitOfWorkProtocol, user: User, item_id: str, quantity: int) -> dict:
    cart = uow.carts.get_or_create(user.id)
    item = uow.carts.get_item_by_id(item_id)
    if item is None or item.cart_id != cart.id:
        raise business_error("NOT_FOUND", "Mục giỏ hàng không tồn tại", 404)
    item.quantity = quantity
    uow.commit()
    return _build_cart_summary(uow, cart)


def remove_item(uow: UnitOfWorkProtocol, user: User, item_id: str) -> None:
    cart = uow.carts.get_by_user(user.id)
    if cart is None:
        raise business_error("NOT_FOUND", "Mục giỏ hàng không tồn tại", 404)
    item = uow.carts.get_item_by_id(item_id)
    if item is None or item.cart_id != cart.id:
        raise business_error("NOT_FOUND", "Mục giỏ hàng không tồn tại", 404)
    uow.carts.delete_item(item)
    uow.commit()
