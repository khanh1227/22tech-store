"""Shared SQLAlchemy query helpers for repository implementations."""
from __future__ import annotations

from typing import TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")


def paginate_scalars(
    session: Session,
    stmt: Select[tuple[T]],
    page: int,
    page_size: int,
) -> tuple[list[T], int]:
    """Execute SQL COUNT(*) and fetch one page of ORM rows."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(session.scalar(count_stmt) or 0)
    items = list(session.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all())
    return items, total
