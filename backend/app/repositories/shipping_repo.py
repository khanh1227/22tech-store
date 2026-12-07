"""SQLAlchemy repository for configurable shipping rules."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ShippingRule
from app.repositories._helpers import paginate_scalars


class SqlAlchemyShippingRuleRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, rule_id: str) -> Optional[ShippingRule]:
        return self._session.get(ShippingRule, rule_id)

    def list_active(self) -> list[ShippingRule]:
        return list(
            self._session.scalars(
                select(ShippingRule)
                .where(ShippingRule.active.is_(True))
                .order_by(ShippingRule.priority.desc(), ShippingRule.name.asc())
            ).all()
        )

    def list_paginated(
        self,
        *,
        active_only: Optional[bool] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[ShippingRule], int]:
        stmt = select(ShippingRule)
        if active_only is True:
            stmt = stmt.where(ShippingRule.active.is_(True))
        elif active_only is False:
            stmt = stmt.where(ShippingRule.active.is_(False))
        stmt = stmt.order_by(ShippingRule.priority.desc(), ShippingRule.created_at.desc())
        return paginate_scalars(self._session, stmt, page, page_size)

    def add(self, rule: ShippingRule) -> ShippingRule:
        self._session.add(rule)
        return rule

    def delete(self, rule: ShippingRule) -> None:
        self._session.delete(rule)
