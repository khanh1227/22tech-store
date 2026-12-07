"""SQLAlchemy Unit of Work coordinating repositories and transaction boundaries."""
from __future__ import annotations

from typing import Annotated, Generator, Optional, Union

from fastapi import Depends
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.db import create_session, get_session
from app.core.errors import business_error
from app.repositories.audit_repo import SqlAlchemyAuditRepository
from app.repositories.auth_repo import (
    SqlAlchemyLoginAttemptRepository,
    SqlAlchemyRefreshTokenRepository,
    SqlAlchemyUserTokenRepository,
)
from app.repositories.cart_repo import SqlAlchemyCartRepository
from app.repositories.catalog_repo import (
    SqlAlchemyCategoryRepository,
    SqlAlchemyProductRepository,
    SqlAlchemySpecRepository,
    SqlAlchemyVariantRepository,
)
from app.repositories.error_log_repo import SqlAlchemyErrorLogRepository
from app.repositories.idempotency_repo import SqlAlchemyIdempotencyRepository
from app.repositories.interfaces import UnitOfWorkProtocol
from app.repositories.inventory_repo import (
    SqlAlchemyInventoryRepository,
    SqlAlchemyStockAdjustmentRepository,
    SqlAlchemyStockMovementRepository,
    SqlAlchemyStockReceiptRepository,
)
from app.repositories.order_repo import SqlAlchemyOrderRepository
from app.repositories.outbox_repo import SqlAlchemyOutboxRepository
from app.repositories.payment_repo import SqlAlchemyPaymentRepository
from app.repositories.rbac_repo import SqlAlchemyRbacRepository
from app.repositories.shipping_repo import SqlAlchemyShippingRuleRepository
from app.repositories.user_repo import SqlAlchemyAddressRepository, SqlAlchemyUserRepository


class SqlAlchemyUnitOfWork:
    """Binds all domain repositories to one SQLAlchemy Session / transaction."""

    def __init__(self, session: Optional[Session] = None, *, owns_session: bool = False) -> None:
        self._session = session or create_session()
        self._owns_session = session is None or owns_session
        self.users = SqlAlchemyUserRepository(self._session)
        self.addresses = SqlAlchemyAddressRepository(self._session)
        self.categories = SqlAlchemyCategoryRepository(self._session)
        self.products = SqlAlchemyProductRepository(self._session)
        self.variants = SqlAlchemyVariantRepository(self._session)
        self.specs = SqlAlchemySpecRepository(self._session)
        self.carts = SqlAlchemyCartRepository(self._session)
        self.orders = SqlAlchemyOrderRepository(self._session)
        self.payments = SqlAlchemyPaymentRepository(self._session)
        self.inventories = SqlAlchemyInventoryRepository(self._session)
        self.receipts = SqlAlchemyStockReceiptRepository(self._session)
        self.adjustments = SqlAlchemyStockAdjustmentRepository(self._session)
        self.stock_movements = SqlAlchemyStockMovementRepository(self._session)
        self.error_logs = SqlAlchemyErrorLogRepository(self._session)
        self.audit_events = SqlAlchemyAuditRepository(self._session)
        self.refresh_tokens = SqlAlchemyRefreshTokenRepository(self._session)
        self.login_attempts = SqlAlchemyLoginAttemptRepository(self._session)
        self.user_tokens = SqlAlchemyUserTokenRepository(self._session)
        self.idempotency_keys = SqlAlchemyIdempotencyRepository(self._session)
        self.outbox = SqlAlchemyOutboxRepository(self._session)
        self.shipping_rules = SqlAlchemyShippingRuleRepository(self._session)
        self.rbac = SqlAlchemyRbacRepository(self._session)

    def flush(self) -> None:
        self._session.flush()

    def commit(self) -> None:
        try:
            self._session.commit()
        except StaleDataError as exc:
            self.rollback()
            raise business_error(
                "VERSION_CONFLICT", "Bản ghi đã bị thay đổi bởi phiên khác", 409,
            ) from exc

    def rollback(self) -> None:
        self._session.rollback()

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            self.close()


def get_uow(session: Annotated[Session, Depends(get_session)]) -> Generator[SqlAlchemyUnitOfWork, None, None]:
    """FastAPI dependency providing a request-scoped Unit of Work."""
    uow = SqlAlchemyUnitOfWork(session, owns_session=False)
    try:
        yield uow
    except Exception:
        uow.rollback()
        raise


UoW = Annotated[UnitOfWorkProtocol, Depends(get_uow)]


def as_uow(target: Union[UnitOfWorkProtocol, Session]) -> tuple[UnitOfWorkProtocol, bool]:
    """Adapt an externally-managed Session into a UoW without auto-committing it."""
    if isinstance(target, Session):
        return SqlAlchemyUnitOfWork(target, owns_session=False), False
    return target, True
