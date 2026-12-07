"""Common enum definitions shared by models, schemas and domain logic."""
from __future__ import annotations

import enum


class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    LOCKED = "LOCKED"


class Role(str, enum.Enum):
    CUSTOMER = "CUSTOMER"
    STAFF = "STAFF"
    ADMIN = "ADMIN"


class ItemStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class OrderSource(str, enum.Enum):
    ONLINE = "ONLINE"
    COUNTER = "COUNTER"


class Fulfillment(str, enum.Enum):
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"
    COUNTER = "COUNTER"


class OrderStatus(str, enum.Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PENDING_FULFILLMENT = "PENDING_FULFILLMENT"
    IN_DELIVERY = "IN_DELIVERY"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class PaymentMethod(str, enum.Enum):
    SANDBOX = "SANDBOX"
    COD = "COD"
    STORE = "STORE"


class PaymentStatus(str, enum.Enum):
    UNPAID = "UNPAID"
    PAID = "PAID"
    REFUNDED = "REFUNDED"


class AttemptStatus(str, enum.Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class PaymentEventType(str, enum.Enum):
    IPN = "IPN"
    RETURN = "RETURN"
    QUERYDR = "QUERYDR"
    REFUND = "REFUND"


class ReviewResolutionAction(str, enum.Enum):
    CONFIRM_PAID = "CONFIRM_PAID"
    CANCEL_AND_REFUND = "CANCEL_AND_REFUND"
    MARK_FAILED = "MARK_FAILED"


class ReservationStatus(str, enum.Enum):
    HELD = "HELD"
    RELEASED = "RELEASED"
    FULFILLED = "FULFILLED"


class ReceiptStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"


class TokenPurpose(str, enum.Enum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    RESET_PASSWORD = "RESET_PASSWORD"


class OutboxStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class StockMovementReason(str, enum.Enum):
    RECEIPT = "RECEIPT"
    SALE = "SALE"
    COUNTER_SALE = "COUNTER_SALE"
    ADJUSTMENT = "ADJUSTMENT"
    CANCEL_RELEASE = "CANCEL_RELEASE"
    RETURN = "RETURN"


TERMINAL_ORDER_STATUSES = {OrderStatus.COMPLETED, OrderStatus.CANCELLED}
