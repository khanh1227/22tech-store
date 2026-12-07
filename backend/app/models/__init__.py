"""SQLAlchemy ORM models (docs/04_DATABASE_DESIGN.md).

All IDs are UUIDs stored as String(36) for cross-DB portability (MySQL/Postgres/SQLite).
All timestamps are normalized to timezone-aware UTC across every DB dialect.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.core.enums import (
    AttemptStatus,
    ItemStatus,
    OrderSource,
    OrderStatus,
    OutboxStatus,
    PaymentStatus,
    ReceiptStatus,
    ReservationStatus,
    Role,
    UserStatus,
)
from app.core.time import ensure_utc, utcnow


class UUIDString(TypeDecorator):
    """Persist UUID as string so it works consistently across MySQL, PostgreSQL, and SQLite."""

    impl = String(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(value) if isinstance(value, uuid.UUID) else value

    def process_result_value(self, value, dialect):
        return value


class UTCDateTime(TypeDecorator):
    """Store UTC timestamps and always return timezone-aware UTC datetimes.

    MySQL DATETIME and SQLite DATETIME drop tzinfo when read back; normalizing here
    prevents offset-naive vs offset-aware comparison errors at the source.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        normalized = ensure_utc(value)
        if normalized is None:
            return None
        if dialect.name in ("mysql", "sqlite"):
            return normalized.replace(tzinfo=None)
        return normalized

    def process_result_value(self, value, dialect):
        return ensure_utc(value)


class Base(DeclarativeBase):
    pass


def _new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default=Role.CUSTOMER.value)
    staff_role_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("staff_roles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=UserStatus.ACTIVE.value)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    addresses: Mapped[List["Address"]] = relationship(back_populates="user")
    cart: Mapped[Optional["Cart"]] = relationship(back_populates="user", uselist=False)
    staff_role: Mapped[Optional["StaffRole"]] = relationship()

    @property
    def is_customer(self) -> bool:
        return self.role == Role.CUSTOMER.value

    @property
    def is_staff_or_admin(self) -> bool:
        return self.role in (Role.STAFF.value, Role.ADMIN.value)

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN.value


class Address(Base):
    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    full_address: Mapped[str] = mapped_column(Text, nullable=False)
    province_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    user: Mapped["User"] = relationship(back_populates="addresses")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=ItemStatus.ACTIVE.value, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    products: Mapped[List["Product"]] = relationship(back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[Optional[str]] = mapped_column(String(280), nullable=True, unique=True, index=True)
    brand: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gallery_urls: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    search_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), default=ItemStatus.ACTIVE.value, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    category: Mapped["Category"] = relationship(back_populates="products")
    variants: Mapped[List["ProductVariant"]] = relationship(back_populates="product")
    images: Mapped[List["ProductImage"]] = relationship(
        back_populates="product",
        order_by="ProductImage.position.asc()",
        cascade="all, delete-orphan",
    )


class ProductVariant(Base):
    __tablename__ = "product_variants"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    barcode: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, unique=True)
    variant_name: Mapped[str] = mapped_column(String(255), nullable=False)
    price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    low_stock_threshold: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), default=ItemStatus.ACTIVE.value, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    product: Mapped["Product"] = relationship(back_populates="variants")
    inventory: Mapped[Optional["Inventory"]] = relationship(back_populates="variant", uselist=False)

    __table_args__ = (CheckConstraint("price_vnd >= 0", name="ck_variant_price_nonneg"),)


class SpecDefinition(Base):
    """A category-level spec definition (docs/04 §B)."""

    __tablename__ = "spec_definitions"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    unit: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_filterable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    __table_args__ = (
        Index("uq_specdef_category_code", "category_id", "code", unique=True),
    )


class SpecValue(Base):
    """Per-variant value for a spec definition (docs/04 §B)."""

    __tablename__ = "spec_values"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False, index=True)
    definition_id: Mapped[str] = mapped_column(ForeignKey("spec_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    value_text: Mapped[str] = mapped_column(String(255), nullable=False)

    __table_args__ = (
        Index("uq_specvalue_variant_def", "variant_id", "definition_id", unique=True),
    )


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    user: Mapped["User"] = relationship(back_populates="cart", uselist=False)
    items: Mapped[List["CartItem"]] = relationship(back_populates="cart")


class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    cart: Mapped["Cart"] = relationship(back_populates="items")

    __table_args__ = (
        Index("uq_cart_item_variant", "cart_id", "variant_id", unique=True),
        CheckConstraint("quantity > 0", name="ck_cart_qty_pos"),
    )


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    order_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default=OrderSource.ONLINE.value)
    fulfillment: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=OrderStatus.PENDING_FULFILLMENT.value)
    recipient_name_snapshot: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    phone_snapshot: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    address_snapshot: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    subtotal_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    shipping_fee_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    payment_deadline_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    pickup_deadline_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    ready_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    carrier: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tracking_code: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    shipped_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_staff_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    customer: Mapped[Optional["User"]] = relationship(foreign_keys=[customer_id])
    items: Mapped[List["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payment: Mapped[Optional["Payment"]] = relationship(back_populates="order", uselist=False)

    __table_args__ = (
        Index("ix_orders_status_created_at", "status", "created_at"),
        Index("ix_orders_source_completed_at", "source", "completed_at"),
        Index("ix_orders_status_payment_deadline", "status", "payment_deadline_at"),
        Index("ix_orders_status_pickup_deadline", "status", "pickup_deadline_at"),
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_snapshot_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    variant_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    sku_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    reservation: Mapped[Optional["StockReservation"]] = relationship(back_populates="order_item", uselist=False)

    __table_args__ = (
        Index("uq_order_item_variant", "order_id", "variant_id", unique=True),
        CheckConstraint("quantity > 0", name="ck_order_item_qty_pos"),
        CheckConstraint("unit_price_snapshot_vnd >= 0", name="ck_order_item_price_nonneg"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=PaymentStatus.UNPAID.value)
    paid_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    refunded_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    refund_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="payment")
    attempts: Mapped[List["PaymentAttempt"]] = relationship(back_populates="payment")


class PaymentAttempt(Base):
    __tablename__ = "payment_attempts"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(30), default="VNPAY", nullable=False)
    merchant_txn_ref: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    provider_txn_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=AttemptStatus.PENDING.value)
    response_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    create_date_gmt7: Mapped[Optional[str]] = mapped_column(String(14), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    payment: Mapped["Payment"] = relationship(back_populates="attempts")

    __table_args__ = (Index("ix_payment_attempts_status", "status"),)


class Inventory(Base):
    __tablename__ = "inventories"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    on_hand_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    held_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    variant: Mapped["ProductVariant"] = relationship(back_populates="inventory")

    __table_args__ = (CheckConstraint("on_hand_qty >= 0", name="ck_inv_onhand_nonneg"),)


class StockReservation(Base):
    __tablename__ = "stock_reservations"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    order_item_id: Mapped[str] = mapped_column(ForeignKey("order_items.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    variant_id: Mapped[Optional[str]] = mapped_column(ForeignKey("product_variants.id"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=ReservationStatus.HELD.value)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)

    order_item: Mapped["OrderItem"] = relationship(back_populates="reservation")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_reservation_qty_pos"),
        Index("ix_stock_reservations_status", "status"),
        Index("ix_stock_reservations_variant_status", "variant_id", "status"),
    )


class StockReceipt(Base):
    __tablename__ = "stock_receipts"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    receipt_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    staff_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=ReceiptStatus.DRAFT.value)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    confirmed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    items: Mapped[List["StockReceiptItem"]] = relationship(back_populates="receipt", cascade="all, delete-orphan")


class StockReceiptItem(Base):
    __tablename__ = "stock_receipt_items"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("stock_receipts.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    receipt: Mapped["StockReceipt"] = relationship(back_populates="items")

    __table_args__ = (
        Index("uq_receipt_item_variant", "receipt_id", "variant_id", unique=True),
        CheckConstraint("quantity > 0", name="ck_receipt_qty_pos"),
    )


class StockAdjustment(Base):
    """Append-only audit of admin inventory adjustments (docs/04 §E)."""

    __tablename__ = "stock_adjustments"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id"), nullable=False, index=True)
    admin_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    qty_before: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    qty_after: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    __table_args__ = (CheckConstraint("quantity_delta <> 0", name="ck_adj_delta_nonzero"),)


class ErrorLog(Base):
    """Persisted application error/warning log entries for auditing and troubleshooting."""

    __tablename__ = "error_logs"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    logger_name: Mapped[str] = mapped_column(String(100), nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    http_method: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    request_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, index=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    traceback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)


class PaymentEvent(Base):
    """Immutable log of gateway IPN / Return / QueryDR / Refund interactions."""

    __tablename__ = "payment_events"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    payment_attempt_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("payment_attempts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="VNPAY")
    event_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    txn_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    provider_txn_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    response_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    transaction_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    signature_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)


class JobLock(Base):
    """Database-backed distributed lock fallback when Redis is not configured."""

    __tablename__ = "job_locks"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    locked_until: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    owner: Mapped[str] = mapped_column(String(128), nullable=False)


class AuditEvent(Base):
    """Business audit trail for sensitive admin/staff mutations."""

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    actor_user_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    before_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)

    __table_args__ = (Index("ix_audit_events_entity_type_id", "entity_type", "entity_id"),)


class RefreshToken(Base):
    """Hashed rotating refresh token families for production auth."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    family_id: Mapped[str] = mapped_column(UUIDString(), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    replaced_by: Mapped[Optional[str]] = mapped_column(UUIDString(), default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class LoginAttempt(Base):
    """Per-email failed login tracking for temporary account lockout."""

    __tablename__ = "login_attempts"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_started_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    locked_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)


class IdempotencyKey(Base):
    """Per-user idempotency key store for order checkout and counter sales."""

    __tablename__ = "idempotency_keys"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)

    __table_args__ = (
        Index("uq_idempotency_user_key", "user_id", "key", unique=True),
    )


class UserToken(Base):
    """Single-use hashed verification & password-reset tokens."""

    __tablename__ = "user_tokens"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class OutboxMessage(Base):
    """Transactional outbox for asynchronous notifications/emails."""

    __tablename__ = "outbox_messages"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    kind: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=OutboxStatus.PENDING.value, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    sent_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, nullable=True)

    __table_args__ = (Index("ix_outbox_messages_status_next_attempt", "status", "next_attempt_at"),)


class DailySalesSummary(Base):
    """Pre-aggregated daily sales metrics by order source (ONLINE | COUNTER)."""

    __tablename__ = "daily_sales_summary"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gross_revenue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=True)

    __table_args__ = (Index("uq_daily_sales_date_source", "date", "source", unique=True),)


class ProductImage(Base):
    """Stored product/variant image metadata referencing object/local storage."""

    __tablename__ = "product_images"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[Optional[str]] = mapped_column(ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alt: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    product: Mapped["Product"] = relationship(back_populates="images")


class StockMovement(Base):
    """Append-only unified stock movement ledger for every on_hand change."""

    __tablename__ = "stock_movements"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    variant_id: Mapped[str] = mapped_column(ForeignKey("product_variants.id"), nullable=False)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    ref_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    ref_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    on_hand_after: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_stock_movements_variant_created", "variant_id", "created_at"),)


class ShippingRule(Base):
    """Configurable shipping fee rules by province (nullable = default fallback) and free-shipping threshold."""

    __tablename__ = "shipping_rules"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    province_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    base_fee_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    free_threshold_vnd: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    per_item_fee_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), default=None, onupdate=utcnow, nullable=True)

    __table_args__ = (
        CheckConstraint("base_fee_vnd >= 0", name="ck_shipping_base_fee_nonneg"),
        CheckConstraint("per_item_fee_vnd >= 0", name="ck_shipping_per_item_nonneg"),
        Index("ix_shipping_rules_active_province_priority", "active", "province_code", "priority"),
    )
    __mapper_args__ = {"version_id_col": version}


class Permission(Base):
    """Granular RBAC permission code catalog."""

    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)


class StaffRole(Base):
    """Named staff permission bundle (e.g., CASHIER, WAREHOUSE, MANAGER)."""

    __tablename__ = "staff_roles"

    id: Mapped[str] = mapped_column(UUIDString(), primary_key=True, default=_new_uuid)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    role_permissions: Mapped[List["StaffRolePermission"]] = relationship(
        back_populates="staff_role", cascade="all, delete-orphan"
    )


class StaffRolePermission(Base):
    """Join table linking StaffRole to Permission."""

    __tablename__ = "staff_role_permissions"

    staff_role_id: Mapped[str] = mapped_column(
        ForeignKey("staff_roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(
        ForeignKey("permissions.code", ondelete="CASCADE"), primary_key=True
    )

    staff_role: Mapped["StaffRole"] = relationship(back_populates="role_permissions")
