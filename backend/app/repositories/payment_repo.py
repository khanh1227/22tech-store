"""SQLAlchemy repository for payments, payment attempts, and payment events."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import AttemptStatus
from app.models import Payment, PaymentAttempt, PaymentEvent
from app.repositories._helpers import paginate_scalars


class SqlAlchemyPaymentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_order_id(self, order_id: str) -> Optional[Payment]:
        return self._session.scalar(select(Payment).where(Payment.order_id == order_id))

    def get_by_id(self, payment_id: str) -> Optional[Payment]:
        return self._session.get(Payment, payment_id)

    def get_with_lock(self, payment_id: str) -> Optional[Payment]:
        return self._session.scalar(
            select(Payment).where(Payment.id == payment_id).with_for_update()
        )

    def add_payment(self, payment: Payment) -> Payment:
        self._session.add(payment)
        return payment

    def list_attempts(self, payment_id: str) -> list[PaymentAttempt]:
        return list(
            self._session.scalars(
                select(PaymentAttempt)
                .where(PaymentAttempt.payment_id == payment_id)
                .order_by(PaymentAttempt.created_at)
            ).all()
        )

    def get_pending_attempt(self, payment_id: str) -> Optional[PaymentAttempt]:
        return self._session.scalar(
            select(PaymentAttempt).where(
                PaymentAttempt.payment_id == payment_id,
                PaymentAttempt.status == AttemptStatus.PENDING.value,
            )
        )

    def list_pending_attempts(self, payment_id: str) -> list[PaymentAttempt]:
        return list(
            self._session.scalars(
                select(PaymentAttempt).where(
                    PaymentAttempt.payment_id == payment_id,
                    PaymentAttempt.status == AttemptStatus.PENDING.value,
                )
            ).all()
        )

    def find_attempt_by_ref(self, ref: str) -> Optional[PaymentAttempt]:
        return self._session.scalar(
            select(PaymentAttempt).where(PaymentAttempt.merchant_txn_ref == ref)
        )

    def add_attempt(self, attempt: PaymentAttempt) -> PaymentAttempt:
        self._session.add(attempt)
        return attempt

    def add_event(self, event: PaymentEvent) -> PaymentEvent:
        self._session.add(event)
        return event

    def list_events_for_payment(self, payment_id: str) -> list[PaymentEvent]:
        attempt_ids = list(
            self._session.scalars(
                select(PaymentAttempt.id).where(PaymentAttempt.payment_id == payment_id)
            ).all()
        )
        if not attempt_ids:
            return []
        return list(
            self._session.scalars(
                select(PaymentEvent)
                .where(PaymentEvent.payment_attempt_id.in_(attempt_ids))
                .order_by(PaymentEvent.created_at.desc())
            ).all()
        )

    def list_requires_review(self, *, page: int = 1, page_size: int = 20) -> tuple[list[Payment], int]:
        stmt = (
            select(Payment)
            .where(Payment.requires_review.is_(True))
            .order_by(Payment.updated_at.desc(), Payment.created_at.desc())
        )
        return paginate_scalars(self._session, stmt, page, page_size)

    def list_requires_review_with_pending_attempts(self) -> list[Payment]:
        stmt = (
            select(Payment)
            .join(PaymentAttempt, PaymentAttempt.payment_id == Payment.id)
            .where(
                Payment.requires_review.is_(True),
                PaymentAttempt.status == AttemptStatus.PENDING.value,
            )
            .distinct()
        )
        return list(self._session.scalars(stmt).all())
