"""SQLAlchemy repository for persisted application error logs."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ErrorLog
from app.repositories._helpers import paginate_scalars


class SqlAlchemyErrorLogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, log: ErrorLog) -> ErrorLog:
        self._session.add(log)
        return log

    def list_paginated(
        self,
        *,
        level: Optional[str] = None,
        error_code: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ErrorLog], int]:
        stmt = select(ErrorLog)
        if level:
            stmt = stmt.where(ErrorLog.level == level.strip().upper())
        if error_code:
            stmt = stmt.where(ErrorLog.error_code == error_code.strip().upper())
        stmt = stmt.order_by(ErrorLog.created_at.desc())
        return paginate_scalars(self._session, stmt, page, page_size)
