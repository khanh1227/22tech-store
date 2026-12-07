"""Order endpoints (docs/05 §4)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Header, Query, Request, status

from app.core.auth import CurrentUser
from app.core.features import validate_checkout_payment
from app.core.logging_config import get_request_id
from app.core.rbac import require_customer
from app.repositories.uow import UoW
from app.schemas import (
    CancelRequest,
    CheckoutRequest,
    CheckoutResponse,
    OrderListItem,
    OrderOut,
    PageOut,
)
from app.services import idempotency_service, order_service

router = APIRouter()


@router.post("/orders", response_model=CheckoutResponse, status_code=status.HTTP_201_CREATED)
def checkout(
    payload: CheckoutRequest,
    request: Request,
    user: CurrentUser,
    uow: UoW,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    require_customer(user)
    validate_checkout_payment(payload.payment_method)
    idem_key = idempotency_service.validate_idempotency_key(idempotency_key)
    if idem_key is None:
        order, next_action = order_service.create_online_order(
            uow,
            user,
            payload.fulfillment,
            payload.payment_method,
            payload.address_id,
            cart_item_ids=payload.cart_item_ids,
            auto_commit=True,
        )
        return CheckoutResponse(order=OrderOut.model_validate(order), next_action=next_action)

    def _work() -> tuple[int, str, CheckoutResponse]:
        order, next_action = order_service.create_online_order(
            uow,
            user,
            payload.fulfillment,
            payload.payment_method,
            payload.address_id,
            cart_item_ids=payload.cart_item_ids,
            auto_commit=False,
        )
        resp = CheckoutResponse(order=OrderOut.model_validate(order), next_action=next_action)
        return status.HTTP_201_CREATED, resp.model_dump_json(), resp

    return idempotency_service.execute_idempotent(
        uow,
        user_id=user.id,
        key=idem_key,
        payload_dict=payload.model_dump(mode="json"),
        request_id=get_request_id(request),
        work=_work,
    )


@router.get("/orders", response_model=PageOut[OrderListItem])
def list_orders(
    user: CurrentUser,
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    require_customer(user)
    items, total = order_service.list_customer_orders(uow, user, page, page_size)
    return PageOut[OrderListItem](
        items=[OrderListItem.model_validate(o) for o in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: str, user: CurrentUser, uow: UoW):
    require_customer(user)
    order = order_service.get_customer_order(uow, user, order_id)
    return OrderOut.model_validate(order)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: str, payload: CancelRequest, user: CurrentUser, uow: UoW):
    require_customer(user)
    order = order_service.cancel_customer_order(uow, user, order_id, payload.reason)
    return OrderOut.model_validate(order)
