"""Staff inventory and stock receipt endpoints (docs/05 §6, P3.2)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.auth import CurrentUser
from app.core.rbac import require_permission
from app.repositories.uow import UoW
from app.schemas import (
    InventoryItemOut,
    LowStockItemOut,
    PageOut,
    ReceiptInput,
    StockMovementOut,
    StockReceiptOut,
)
from app.services import inventory_service

router = APIRouter()


@router.get(
    "/staff/inventory",
    response_model=PageOut[InventoryItemOut],
    dependencies=[Depends(require_permission("inventory.view"))],
)
def staff_inventory(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = inventory_service.inventory_items(uow, page, page_size)
    return PageOut[InventoryItemOut](
        items=[InventoryItemOut(**i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/staff/inventory/low-stock",
    response_model=PageOut[LowStockItemOut],
    dependencies=[Depends(require_permission("inventory.low_stock"))],
)
def staff_low_stock(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = inventory_service.list_low_stock_items(uow, page=page, page_size=page_size)
    return PageOut[LowStockItemOut](
        items=[LowStockItemOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/staff/stock-movements",
    response_model=PageOut[StockMovementOut],
    dependencies=[Depends(require_permission("inventory.movements"))],
)
def staff_stock_movements(
    uow: UoW,
    variant_id: Optional[str] = Query(default=None),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    from_: Optional[str] = Query(default=None, alias="from"),
    to_: Optional[str] = Query(default=None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = inventory_service.list_stock_movements(
        uow,
        variant_id=variant_id,
        from_date=from_date or from_,
        to_date=to_date or to_,
        page=page,
        page_size=page_size,
    )
    return PageOut[StockMovementOut](
        items=[StockMovementOut.model_validate(m) for m in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/staff/stock-receipts",
    response_model=PageOut[StockReceiptOut],
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_list(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = inventory_service.list_receipts(uow, page, page_size)
    return PageOut[StockReceiptOut](
        items=[StockReceiptOut.model_validate(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/staff/stock-receipts",
    response_model=StockReceiptOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_create(payload: ReceiptInput, user: CurrentUser, uow: UoW):
    items = [{"variant_id": i.variant_id, "quantity": i.quantity} for i in payload.items]
    receipt = inventory_service.create_receipt(uow, user, items)
    return StockReceiptOut.model_validate(receipt)


@router.get(
    "/staff/stock-receipts/{receipt_id}",
    response_model=StockReceiptOut,
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_detail(receipt_id: str, uow: UoW):
    receipt = inventory_service.get_receipt(uow, receipt_id)
    return StockReceiptOut.model_validate(receipt)


@router.put(
    "/staff/stock-receipts/{receipt_id}",
    response_model=StockReceiptOut,
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_replace(receipt_id: str, payload: ReceiptInput, user: CurrentUser, uow: UoW):
    items = [{"variant_id": i.variant_id, "quantity": i.quantity} for i in payload.items]
    receipt = inventory_service.replace_draft_receipt(uow, user, receipt_id, items)
    return StockReceiptOut.model_validate(receipt)


@router.delete(
    "/staff/stock-receipts/{receipt_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_delete(receipt_id: str, user: CurrentUser, uow: UoW):
    inventory_service.delete_draft_receipt(uow, user, receipt_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/staff/stock-receipts/{receipt_id}/confirm",
    response_model=StockReceiptOut,
    dependencies=[Depends(require_permission("inventory.receipts"))],
)
def receipt_confirm(receipt_id: str, user: CurrentUser, uow: UoW):
    receipt = inventory_service.confirm_receipt(uow, user, receipt_id)
    return StockReceiptOut.model_validate(receipt)
