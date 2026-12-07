"""Repository abstractions and SQLAlchemy implementations."""
from app.repositories.interfaces import (
    AddressRepositoryProtocol,
    CartRepositoryProtocol,
    CategoryRepositoryProtocol,
    ErrorLogRepositoryProtocol,
    InventoryRepositoryProtocol,
    OrderRepositoryProtocol,
    PaymentRepositoryProtocol,
    ProductRepositoryProtocol,
    SpecRepositoryProtocol,
    StockAdjustmentRepositoryProtocol,
    StockReceiptRepositoryProtocol,
    UnitOfWorkProtocol,
    UserRepositoryProtocol,
    VariantRepositoryProtocol,
)
from app.repositories.uow import SqlAlchemyUnitOfWork, UoW, as_uow, get_uow

__all__ = [
    "AddressRepositoryProtocol",
    "CartRepositoryProtocol",
    "CategoryRepositoryProtocol",
    "ErrorLogRepositoryProtocol",
    "InventoryRepositoryProtocol",
    "OrderRepositoryProtocol",
    "PaymentRepositoryProtocol",
    "ProductRepositoryProtocol",
    "SpecRepositoryProtocol",
    "StockAdjustmentRepositoryProtocol",
    "StockReceiptRepositoryProtocol",
    "UnitOfWorkProtocol",
    "UserRepositoryProtocol",
    "VariantRepositoryProtocol",
    "SqlAlchemyUnitOfWork",
    "UoW",
    "as_uow",
    "get_uow",
]
