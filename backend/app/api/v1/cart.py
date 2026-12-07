"""Cart endpoints (docs/05 §4)."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.core.auth import CurrentUser
from app.core.features import validate_checkout_payment
from app.core.rbac import require_customer
from app.repositories.uow import UoW
from app.schemas import CartItemInput, CartOut, QuantityPatch, ShippingQuoteOut
from app.services import cart_service, shipping_service

router = APIRouter()


@router.get("/cart", response_model=CartOut)
def get_cart(user: CurrentUser, uow: UoW):
    require_customer(user)
    return CartOut.model_validate(cart_service.get_cart_summary(uow, user))


@router.post("/cart/items", response_model=CartOut)
def add_cart_item(payload: CartItemInput, user: CurrentUser, uow: UoW):
    require_customer(user)
    summary = cart_service.add_item(uow, user, payload.variant_id, payload.quantity)
    return CartOut.model_validate(summary)


@router.patch("/cart/items/{item_id}", response_model=CartOut)
def update_cart_item(item_id: str, payload: QuantityPatch, user: CurrentUser, uow: UoW):
    require_customer(user)
    summary = cart_service.update_item(uow, user, item_id, payload.quantity)
    return CartOut.model_validate(summary)


@router.delete("/cart/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_cart_item(item_id: str, user: CurrentUser, uow: UoW):
    require_customer(user)
    cart_service.remove_item(uow, user, item_id)
    return None


@router.get("/cart/shipping-quote", response_model=ShippingQuoteOut)
def get_shipping_quote(
    user: CurrentUser,
    uow: UoW,
    address_id: Optional[str] = Query(default=None),
    fulfillment: str = Query(default="DELIVERY", pattern="^(DELIVERY|PICKUP)$"),
    payment_method: Optional[str] = Query(default=None, pattern="^(SANDBOX|COD|STORE)$"),
    cart_item_ids: Optional[List[str]] = Query(default=None),
):
    require_customer(user)
    validate_checkout_payment(payment_method)
    data = shipping_service.quote_cart_shipping(
        uow,
        user,
        address_id=address_id,
        fulfillment=fulfillment,
        cart_item_ids=cart_item_ids,
    )
    return ShippingQuoteOut.model_validate(data)
