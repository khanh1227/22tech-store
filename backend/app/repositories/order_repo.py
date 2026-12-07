"""SQLAlchemy repository for orders and order items."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import and_, exists, func, not_, select
from sqlalchemy.orm import Session, selectinload

from app.core.enums import OrderSource, OrderStatus, PaymentStatus
from app.core.time import ensure_utc, utcnow
from app.models import DailySalesSummary, Order, OrderItem, Payment
from app.repositories._helpers import paginate_scalars


class SqlAlchemyOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, order_id: str) -> Optional[Order]:
        return self._session.scalar(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.payment))
            .where(Order.id == order_id)
        )

    def get_with_lock(self, order_id: str) -> Optional[Order]:
        return self._session.scalar(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )

    def list_items(self, order_id: str) -> list[OrderItem]:
        return list(
            self._session.scalars(select(OrderItem).where(OrderItem.order_id == order_id)).all()
        )

    def list_by_customer(
        self, customer_id: str, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[Order], int]:
        stmt = (
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.payment))
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
        )
        return paginate_scalars(self._session, stmt, page, page_size)

    def list_staff(
        self,
        *,
        status: Optional[str] = None,
        source: Optional[str] = None,
        fulfillment: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Order], int]:
        stmt = select(Order).options(selectinload(Order.items), selectinload(Order.payment))
        if status:
            stmt = stmt.where(Order.status == status)
        if source:
            stmt = stmt.where(Order.source == source)
        if fulfillment:
            stmt = stmt.where(Order.fulfillment == fulfillment)
        stmt = stmt.order_by(Order.created_at.desc())
        return paginate_scalars(self._session, stmt, page, page_size)

    def list_overdue_sandbox(self, now: datetime) -> list[Order]:
        return list(
            self._session.scalars(
                select(Order).where(
                    Order.status == OrderStatus.PENDING_PAYMENT.value,
                    Order.payment_deadline_at.isnot(None),
                    Order.payment_deadline_at <= now,
                )
            ).all()
        )

    def list_completed_paid(
        self, *, from_dt: Optional[datetime] = None, to_dt: Optional[datetime] = None
    ) -> list[Order]:
        stmt = (
            select(Order)
            .join(Payment, Payment.order_id == Order.id)
            .options(selectinload(Order.payment))
            .where(
                Order.status == OrderStatus.COMPLETED.value,
                Order.completed_at.isnot(None),
                Payment.status == PaymentStatus.PAID.value,
            )
        )
        if from_dt is not None:
            stmt = stmt.where(Order.completed_at >= from_dt)
        if to_dt is not None:
            stmt = stmt.where(Order.completed_at <= to_dt)
        return list(self._session.scalars(stmt).all())

    def aggregate_revenue_by_day_source(
        self,
        *,
        from_dt: Optional[datetime] = None,
        to_dt: Optional[datetime] = None,
        source: Optional[str] = None,
    ) -> list[dict]:
        """Aggregate COMPLETED+PAID revenue using daily_sales_summary for closed days + SQL GROUP BY for live/unsummarized days."""
        today_date = utcnow().date()
        norm_from = ensure_utc(from_dt)
        norm_to = ensure_utc(to_dt)
        from_d = norm_from.date() if norm_from is not None else None
        to_d = norm_to.date() if norm_to is not None else None

        merged: dict[tuple[str, str], dict] = {}

        # 1. Read closed days from daily_sales_summary (< today_date)
        sum_stmt = select(
            DailySalesSummary.date,
            DailySalesSummary.source,
            DailySalesSummary.orders_count,
            DailySalesSummary.items_count,
            DailySalesSummary.gross_revenue,
        ).where(DailySalesSummary.date < today_date)
        if from_d is not None:
            sum_stmt = sum_stmt.where(DailySalesSummary.date >= from_d)
        if to_d is not None:
            sum_stmt = sum_stmt.where(DailySalesSummary.date <= to_d)
        if source:
            sum_stmt = sum_stmt.where(DailySalesSummary.source == source)

        for row_date, row_source, orders_cnt, items_cnt, rev in self._session.execute(sum_stmt).all():
            day_str = row_date.isoformat() if hasattr(row_date, "isoformat") else str(row_date)[:10]
            key = (day_str, str(row_source))
            merged[key] = {
                "date": day_str,
                "source": str(row_source),
                "orders_count": int(orders_cnt or 0),
                "items_count": int(items_cnt or 0),
                "revenue_vnd": int(rev or 0),
            }

        # 2. Live SQL GROUP BY for today OR any closed date not yet present in daily_sales_summary
        day_expr = func.date(Order.completed_at)
        has_summary = exists(
            select(DailySalesSummary.id).where(
                and_(
                    DailySalesSummary.date == day_expr,
                    DailySalesSummary.source == Order.source,
                )
            )
        )
        today_start = datetime.combine(today_date, time.min, tzinfo=timezone.utc)
        live_stmt = (
            select(
                day_expr.label("day"),
                Order.source.label("source"),
                func.count(Order.id).label("orders_count"),
                func.coalesce(func.sum(Order.total_amount_vnd), 0).label("gross_revenue"),
            )
            .join(Payment, Payment.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED.value,
                Order.completed_at.isnot(None),
                Payment.status == PaymentStatus.PAID.value,
                (Order.completed_at >= today_start) | not_(has_summary),
            )
            .group_by(day_expr, Order.source)
        )
        if from_dt is not None:
            live_stmt = live_stmt.where(Order.completed_at >= from_dt)
        if to_dt is not None:
            live_stmt = live_stmt.where(Order.completed_at <= to_dt)
        if source:
            live_stmt = live_stmt.where(Order.source == source)

        for row_date, row_source, orders_cnt, rev in self._session.execute(live_stmt).all():
            day_str = row_date.isoformat() if hasattr(row_date, "isoformat") else str(row_date)[:10]
            key = (day_str, str(row_source))
            merged[key] = {
                "date": day_str,
                "source": str(row_source),
                "orders_count": int(orders_cnt or 0),
                "items_count": 0,
                "revenue_vnd": int(rev or 0),
            }

        return [v for _, v in sorted(merged.items()) if v["orders_count"] > 0 or v["revenue_vnd"] > 0]

    def rebuild_daily_sales_summary(self, dates: list[date]) -> int:
        """Rebuild daily_sales_summary rows for the given UTC dates."""
        updated = 0
        for target_date in dates:
            day_start = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
            day_end = datetime.combine(target_date, time(23, 59, 59, 999999), tzinfo=timezone.utc)

            order_rows = self._session.execute(
                select(
                    Order.source,
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.total_amount_vnd), 0),
                )
                .join(Payment, Payment.order_id == Order.id)
                .where(
                    Order.status == OrderStatus.COMPLETED.value,
                    Order.completed_at.isnot(None),
                    Order.completed_at >= day_start,
                    Order.completed_at <= day_end,
                    Payment.status == PaymentStatus.PAID.value,
                )
                .group_by(Order.source)
            ).all()
            order_map = {str(src): (int(cnt or 0), int(rev or 0)) for src, cnt, rev in order_rows}

            item_rows = self._session.execute(
                select(
                    Order.source,
                    func.coalesce(func.sum(OrderItem.quantity), 0),
                )
                .join(OrderItem, OrderItem.order_id == Order.id)
                .join(Payment, Payment.order_id == Order.id)
                .where(
                    Order.status == OrderStatus.COMPLETED.value,
                    Order.completed_at.isnot(None),
                    Order.completed_at >= day_start,
                    Order.completed_at <= day_end,
                    Payment.status == PaymentStatus.PAID.value,
                )
                .group_by(Order.source)
            ).all()
            item_map = {str(src): int(iqty or 0) for src, iqty in item_rows}

            now = utcnow()
            for src in (OrderSource.ONLINE.value, OrderSource.COUNTER.value):
                orders_cnt, gross_rev = order_map.get(src, (0, 0))
                items_cnt = item_map.get(src, 0)
                existing = self._session.scalar(
                    select(DailySalesSummary).where(
                        DailySalesSummary.date == target_date,
                        DailySalesSummary.source == src,
                    )
                )
                if existing is None:
                    self._session.add(
                        DailySalesSummary(
                            date=target_date,
                            source=src,
                            orders_count=orders_cnt,
                            items_count=items_cnt,
                            gross_revenue=gross_rev,
                            updated_at=now,
                        )
                    )
                else:
                    existing.orders_count = orders_cnt
                    existing.items_count = items_cnt
                    existing.gross_revenue = gross_rev
                    existing.updated_at = now
                updated += 1
        self._session.flush()
        return updated

    def top_products(
        self,
        *,
        from_dt: Optional[datetime] = None,
        to_dt: Optional[datetime] = None,
        source: Optional[str] = None,
        sort_by: str = "qty",
        limit: int = 10,
    ) -> list[dict]:
        """Aggregate top selling variants in SQL from COMPLETED+PAID orders."""
        qty_col = func.coalesce(func.sum(OrderItem.quantity), 0).label("qty_sold")
        rev_col = func.coalesce(
            func.sum(OrderItem.quantity * OrderItem.unit_price_snapshot_vnd), 0
        ).label("revenue_vnd")
        stmt = (
            select(
                OrderItem.variant_id,
                OrderItem.sku_snapshot,
                OrderItem.product_name_snapshot,
                OrderItem.variant_name_snapshot,
                qty_col,
                rev_col,
            )
            .join(Order, OrderItem.order_id == Order.id)
            .join(Payment, Payment.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED.value,
                Order.completed_at.isnot(None),
                Payment.status == PaymentStatus.PAID.value,
            )
            .group_by(
                OrderItem.variant_id,
                OrderItem.sku_snapshot,
                OrderItem.product_name_snapshot,
                OrderItem.variant_name_snapshot,
            )
        )
        if from_dt is not None:
            stmt = stmt.where(Order.completed_at >= from_dt)
        if to_dt is not None:
            stmt = stmt.where(Order.completed_at <= to_dt)
        if source:
            stmt = stmt.where(Order.source == source)

        if sort_by == "revenue":
            stmt = stmt.order_by(rev_col.desc(), qty_col.desc(), OrderItem.sku_snapshot.asc())
        else:
            stmt = stmt.order_by(qty_col.desc(), rev_col.desc(), OrderItem.sku_snapshot.asc())
        stmt = stmt.limit(limit)

        rows = self._session.execute(stmt).all()
        return [
            {
                "variant_id": str(vid),
                "sku": str(sku),
                "product_name": str(pname),
                "variant_name": str(vname),
                "qty_sold": int(q or 0),
                "revenue_vnd": int(r or 0),
            }
            for vid, sku, pname, vname, q, r in rows
        ]

    def add(self, order: Order) -> Order:
        self._session.add(order)
        return order

    def add_item(self, item: OrderItem) -> OrderItem:
        self._session.add(item)
        return item
