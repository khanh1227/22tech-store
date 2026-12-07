"""SQLAlchemy repositories for inventory, reservations, receipts, and adjustments."""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.enums import ItemStatus, ReservationStatus
from app.core.errors import business_error
from app.core.time import utcnow
from app.models import (
    Inventory,
    OrderItem,
    Product,
    ProductVariant,
    StockAdjustment,
    StockMovement,
    StockReceipt,
    StockReceiptItem,
    StockReservation,
)
from app.repositories._helpers import paginate_scalars


class SqlAlchemyInventoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_by_variants(self, variant_ids: Iterable[str]) -> dict[str, Inventory]:
        """SELECT ... FOR UPDATE ordered by variant_id to avoid deadlocks."""
        ids = sorted({v for v in variant_ids if v})
        if not ids:
            return {}
        rows = (
            self._session.scalars(
                select(Inventory)
                .where(Inventory.variant_id.in_(ids))
                .order_by(Inventory.variant_id.asc())
                .with_for_update()
            ).all()
        )
        by_id = {r.variant_id: r for r in rows}
        for vid in ids:
            if vid not in by_id:
                raise business_error("NOT_FOUND", "Không tìm thấy thông tin tồn kho", 404)
        return by_id

    def readonly_map(self, variant_ids: Iterable[str]) -> dict[str, Inventory]:
        ids = sorted({v for v in variant_ids if v})
        if not ids:
            return {}
        rows = self._session.scalars(select(Inventory).where(Inventory.variant_id.in_(ids))).all()
        return {r.variant_id: r for r in rows}

    def held_qty_map(self, variant_ids: Iterable[str]) -> dict[str, int]:
        ids = sorted({v for v in variant_ids if v})
        result: dict[str, int] = {vid: 0 for vid in ids}
        if not ids:
            return result
        rows = self._session.execute(
            select(Inventory.variant_id, Inventory.held_qty).where(Inventory.variant_id.in_(ids))
        ).all()
        for vid, qty in rows:
            result[vid] = int(qty or 0)
        return result

    def ensure_row(self, variant_id: str) -> Inventory:
        inv = self._session.scalar(select(Inventory).where(Inventory.variant_id == variant_id))
        if inv is None:
            inv = Inventory(variant_id=variant_id, on_hand_qty=0, held_qty=0)
            self._session.add(inv)
            self._session.flush()
        return inv

    def reconcile_held_qty(self) -> list[dict]:
        """Compare Inventory.held_qty against SUM(HELD stock_reservations) and fix any drift under lock."""
        held_rows = self._session.execute(
            select(
                OrderItem.variant_id,
                func.sum(StockReservation.quantity),
            )
            .join(StockReservation, StockReservation.order_item_id == OrderItem.id)
            .where(StockReservation.status == ReservationStatus.HELD.value)
            .group_by(OrderItem.variant_id)
        ).all()
        expected_map = {str(vid): int(qty or 0) for vid, qty in held_rows}

        inv_rows = self._session.scalars(select(Inventory).order_by(Inventory.variant_id.asc())).all()
        drifted_ids = [
            inv.variant_id
            for inv in inv_rows
            if int(inv.held_qty or 0) != expected_map.get(inv.variant_id, 0)
        ]
        if not drifted_ids:
            return []

        locked = self.lock_by_variants(drifted_ids)
        # Re-query expected sums for drifted variants under row locks.
        recheck_rows = self._session.execute(
            select(
                OrderItem.variant_id,
                func.sum(StockReservation.quantity),
            )
            .join(StockReservation, StockReservation.order_item_id == OrderItem.id)
            .where(
                OrderItem.variant_id.in_(drifted_ids),
                StockReservation.status == ReservationStatus.HELD.value,
            )
            .group_by(OrderItem.variant_id)
        ).all()
        recheck_map = {str(vid): int(qty or 0) for vid, qty in recheck_rows}

        drifts: list[dict] = []
        for vid in sorted(locked.keys()):
            inv = locked[vid]
            old_held = int(inv.held_qty or 0)
            new_held = recheck_map.get(vid, 0)
            if old_held != new_held:
                inv.held_qty = new_held
                drifts.append(
                    {
                        "variant_id": vid,
                        "old_held_qty": old_held,
                        "new_held_qty": new_held,
                    }
                )
        self._session.flush()
        return drifts

    def list_low_stock(
        self,
        *,
        default_threshold: int,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        threshold_expr = func.coalesce(ProductVariant.low_stock_threshold, default_threshold)
        avail_expr = Inventory.on_hand_qty - Inventory.held_qty
        base = (
            select(
                ProductVariant.id,
                ProductVariant.sku,
                ProductVariant.variant_name,
                Product.name,
                Inventory.on_hand_qty,
                Inventory.held_qty,
                threshold_expr.label("threshold"),
            )
            .join(Inventory, Inventory.variant_id == ProductVariant.id)
            .join(Product, Product.id == ProductVariant.product_id)
            .where(
                ProductVariant.status == ItemStatus.ACTIVE.value,
                Product.status == ItemStatus.ACTIVE.value,
                avail_expr < threshold_expr,
            )
        )
        total = int(
            self._session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        rows = self._session.execute(
            base.order_by(avail_expr.asc(), ProductVariant.sku.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            {
                "variant_id": str(vid),
                "sku": str(sku),
                "variant_name": str(vname),
                "product_name": str(pname),
                "on_hand_qty": int(on_hand or 0),
                "held_qty": int(held or 0),
                "available_qty": max(0, int(on_hand or 0) - int(held or 0)),
                "threshold": int(thresh or default_threshold),
            }
            for vid, sku, vname, pname, on_hand, held, thresh in rows
        ]
        return items, total

    def list_held_reservations(self, order_item_ids: Iterable[str]) -> list[StockReservation]:
        ids = [i for i in order_item_ids if i]
        if not ids:
            return []
        return list(
            self._session.scalars(
                select(StockReservation).where(
                    StockReservation.order_item_id.in_(ids),
                    StockReservation.status == ReservationStatus.HELD.value,
                )
            ).all()
        )

    def add_reservation(self, reservation: StockReservation) -> StockReservation:
        self._session.add(reservation)
        return reservation

    def release_held(self, order_item_ids: Iterable[str]) -> None:
        self._resolve_held(order_item_ids, ReservationStatus.RELEASED.value)

    def fulfill_held(self, order_item_ids: Iterable[str]) -> None:
        self._resolve_held(order_item_ids, ReservationStatus.FULFILLED.value)

    def _resolve_held(self, order_item_ids: Iterable[str], target_status: str) -> None:
        ids = [i for i in order_item_ids if i]
        if not ids:
            return
        self._session.execute(
            update(StockReservation)
            .where(
                StockReservation.order_item_id.in_(ids),
                StockReservation.status == ReservationStatus.HELD.value,
            )
            .values(status=target_status, resolved_at=utcnow())
        )


class SqlAlchemyStockReceiptRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, receipt_id: str) -> Optional[StockReceipt]:
        return self._session.get(StockReceipt, receipt_id)

    def get_with_lock(self, receipt_id: str) -> Optional[StockReceipt]:
        return self._session.scalar(
            select(StockReceipt).where(StockReceipt.id == receipt_id).with_for_update()
        )

    def list_items(self, receipt_id: str) -> list[StockReceiptItem]:
        return list(
            self._session.scalars(
                select(StockReceiptItem).where(StockReceiptItem.receipt_id == receipt_id)
            ).all()
        )

    def list_items_map(self, receipt_ids: Iterable[str]) -> dict[str, list[StockReceiptItem]]:
        ids = sorted({rid for rid in receipt_ids if rid})
        grouped: dict[str, list[StockReceiptItem]] = {rid: [] for rid in ids}
        if not ids:
            return grouped
        for item in self._session.scalars(
            select(StockReceiptItem).where(StockReceiptItem.receipt_id.in_(ids))
        ).all():
            grouped.setdefault(item.receipt_id, []).append(item)
        return grouped

    def list_paginated(self, *, page: int = 1, page_size: int = 20) -> tuple[list[StockReceipt], int]:
        stmt = select(StockReceipt).order_by(StockReceipt.created_at.desc())
        return paginate_scalars(self._session, stmt, page, page_size)

    def add(self, receipt: StockReceipt) -> StockReceipt:
        self._session.add(receipt)
        return receipt

    def replace_items(self, receipt_id: str, items: list[tuple[str, int]]) -> None:
        for existing in self.list_items(receipt_id):
            self._session.delete(existing)
        self._session.flush()
        for variant_id, quantity in items:
            self._session.add(
                StockReceiptItem(receipt_id=receipt_id, variant_id=variant_id, quantity=quantity)
            )
        self._session.flush()

    def delete(self, receipt: StockReceipt) -> None:
        self._session.delete(receipt)


class SqlAlchemyStockAdjustmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, adjustment: StockAdjustment) -> StockAdjustment:
        self._session.add(adjustment)
        return adjustment

    def list_paginated(self, *, page: int = 1, page_size: int = 20) -> tuple[list[StockAdjustment], int]:
        stmt = select(StockAdjustment).order_by(StockAdjustment.created_at.desc())
        return paginate_scalars(self._session, stmt, page, page_size)


class SqlAlchemyStockMovementRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, movement: StockMovement) -> StockMovement:
        self._session.add(movement)
        return movement

    def list_paginated(
        self,
        *,
        variant_id: Optional[str] = None,
        from_dt: Optional[datetime] = None,
        to_dt: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[StockMovement], int]:
        stmt = select(StockMovement)
        if variant_id:
            stmt = stmt.where(StockMovement.variant_id == variant_id)
        if from_dt is not None:
            stmt = stmt.where(StockMovement.created_at >= from_dt)
        if to_dt is not None:
            stmt = stmt.where(StockMovement.created_at <= to_dt)
        stmt = stmt.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        return paginate_scalars(self._session, stmt, page, page_size)
