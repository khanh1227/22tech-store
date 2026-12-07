"""SQLAlchemy repository for transactional outbox messages."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import OutboxStatus
from app.models import OutboxMessage


class SqlAlchemyOutboxRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, msg: OutboxMessage) -> OutboxMessage:
        self._session.add(msg)
        return msg

    def list_due(self, now: datetime, limit: int = 50) -> list[OutboxMessage]:
        return list(
            self._session.scalars(
                select(OutboxMessage)
                .where(
                    OutboxMessage.status == OutboxStatus.PENDING.value,
                    OutboxMessage.next_attempt_at <= now,
                )
                .order_by(OutboxMessage.created_at.asc())
                .limit(limit)
            ).all()
        )

    def has_recent_low_stock(self, variant_id: str, since: datetime) -> bool:
        row = self._session.scalar(
            select(OutboxMessage.id)
            .where(
                OutboxMessage.kind == "LOW_STOCK",
                OutboxMessage.created_at >= since,
                OutboxMessage.payload_json.like(f'%"{variant_id}"%'),
            )
            .limit(1)
        )
        return row is not None
