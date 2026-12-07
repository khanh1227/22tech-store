"""Staff fulfillment endpoints (docs/05 §6, P3.1/P3.2)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.core.auth import CurrentUser
from app.core.features import require_feature
from app.core.logging_config import get_request_id
from app.core.rbac import require_permission
from app.repositories.uow import UoW
from app.schemas import (
    CompleteRequest,
    CounterOrderInput,
    DispatchRequest,
    OrderListItem,
    OrderOut,
    PageOut,
    ProductOut,
    VariantLookupOut,
)
from app.services import catalog_service, idempotency_service, order_service, staff_service

router = APIRouter()


@router.get(
    "/staff/orders",
    response_model=PageOut[OrderListItem],
    dependencies=[Depends(require_permission("orders.view"))],
)
def staff_orders(
    uow: UoW,
    order_status: Optional[str] = Query(default=None, alias="status"),
    source: Optional[str] = Query(default=None),
    fulfillment: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    items, total = order_service.list_staff_orders(
        uow,
        status=order_status,
        source=source,
        fulfillment=fulfillment,
        page=page,
        page_size=page_size,
    )
    return PageOut[OrderListItem](
        items=[OrderListItem.model_validate(o) for o in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/staff/orders/{order_id}",
    response_model=OrderOut,
    dependencies=[Depends(require_permission("orders.view"))],
)
def staff_order_detail(order_id: str, uow: UoW):
    order = order_service.get_staff_order(uow, order_id)
    return OrderOut.model_validate(order)


@router.get(
    "/staff/orders/{order_id}/receipt",
    dependencies=[Depends(require_permission("orders.receipt"))],
)
def staff_order_receipt(order_id: str, uow: UoW):
    html_content = staff_service.render_order_receipt_html(uow, order_id)
    return Response(content=html_content, media_type="text/html; charset=utf-8")


@router.get(
    "/staff/variants/lookup",
    response_model=VariantLookupOut,
    dependencies=[Depends(require_permission("variants.lookup")), Depends(require_feature("FEATURE_COUNTER_SALE"))],
)
def staff_variant_lookup(
    uow: UoW,
    code: str = Query(..., min_length=1, max_length=120),
):
    data = staff_service.lookup_variant_by_code(uow, code)
    return VariantLookupOut.model_validate(data)


@router.post(
    "/staff/orders/{order_id}/dispatch",
    response_model=OrderOut,
    dependencies=[Depends(require_permission("orders.dispatch"))],
)
def dispatch(order_id: str, payload: DispatchRequest, user: CurrentUser, uow: UoW):
    order = staff_service.dispatch_order(
        uow,
        order_id,
        user,
        carrier=payload.carrier,
        tracking_code=payload.tracking_code,
    )
    return OrderOut.model_validate(order)


@router.post(
    "/staff/orders/{order_id}/mark-ready",
    response_model=OrderOut,
    dependencies=[Depends(require_permission("orders.fulfill"))],
)
def mark_ready(order_id: str, user: CurrentUser, uow: UoW):
    order = staff_service.mark_pickup_ready(uow, order_id, user)
    return OrderOut.model_validate(order)


@router.post(
    "/staff/orders/{order_id}/complete",
    response_model=OrderOut,
    dependencies=[Depends(require_permission("orders.fulfill"))],
)
def complete(order_id: str, payload: CompleteRequest, user: CurrentUser, uow: UoW):
    order = staff_service.complete_order(uow, order_id, user, payload.payment_collected)
    return OrderOut.model_validate(order)


@router.post(
    "/staff/orders/{order_id}/cancel-overdue-pickup",
    response_model=OrderOut,
    dependencies=[Depends(require_permission("orders.fulfill"))],
)
def cancel_overdue_pickup(order_id: str, user: CurrentUser, uow: UoW):
    order = staff_service.cancel_overdue_pickup(uow, order_id, user)
    return OrderOut.model_validate(order)


@router.get(
    "/staff/products",
    response_model=PageOut[ProductOut],
    dependencies=[Depends(require_permission("catalog.staff_view"))],
)
def staff_products(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = catalog_service.list_products(
        uow, page=page, page_size=page_size, active_only=False
    )
    return PageOut[ProductOut](
        items=[ProductOut.model_validate(d) for d in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/staff/counter-orders",
    response_model=OrderOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("orders.counter_sale")), Depends(require_feature("FEATURE_COUNTER_SALE"))],
)
def counter_order(
    payload: CounterOrderInput,
    request: Request,
    user: CurrentUser,
    uow: UoW,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    idem_key = idempotency_service.validate_idempotency_key(idempotency_key)
    items = [{"variant_id": i.variant_id, "quantity": i.quantity} for i in payload.items]
    if idem_key is None:
        order = staff_service.create_counter_order(
            uow,
            user,
            items,
            payload.payment_collected,
            auto_commit=True,
        )
        return OrderOut.model_validate(order)

    def _work() -> tuple[int, str, OrderOut]:
        order = staff_service.create_counter_order(
            uow,
            user,
            items,
            payload.payment_collected,
            auto_commit=False,
        )
        resp = OrderOut.model_validate(order)
        return status.HTTP_201_CREATED, resp.model_dump_json(), resp

    return idempotency_service.execute_idempotent(
        uow,
        user_id=user.id,
        key=idem_key,
        payload_dict=payload.model_dump(mode="json"),
        request_id=get_request_id(request),
        work=_work,
    )
