"""SQLAlchemy repository for request idempotency keys (claim-first concurrency safe)."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import IdempotencyKey


class SqlAlchemyIdempotencyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: str, key: str) -> Optional[IdempotencyKey]:
        return self._session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
            )
        )

    def get_with_lock(self, user_id: str, key: str) -> Optional[IdempotencyKey]:
        return self._session.scalar(
            select(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
            )
            .with_for_update()
        )

    def try_insert_claim(self, record: IdempotencyKey) -> bool:
        """Insert an IN_PROGRESS claim row and commit immediately.

        Returns True if this caller claimed the key, False on unique conflict.
        """
        try:
            self._session.add(record)
            self._session.commit()
            return True
        except IntegrityError:
            self._session.rollback()
            return False

    def delete_by_key(self, user_id: str, key: str) -> None:
        self._session.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
            )
        )

    def add(self, record: IdempotencyKey) -> IdempotencyKey:
        self._session.add(record)
        return record
