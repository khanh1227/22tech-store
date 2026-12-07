"""Cart, order, payment, staff, inventory, receipt, admin and report schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.shipping import build_tracking_url
from app.schemas.catalog import PageOut as PageOut


class CartItemInput(BaseModel):
    variant_id: str
    quantity: int = Field(ge=1)


class QuantityPatch(BaseModel):
    quantity: int = Field(ge=1)


class CartItemOut(BaseModel):
    id: str
    variant_id: str
    quantity: int
    unit_price_vnd: int
    line_total_vnd: int
    variant_name: Optional[str] = None
    sku: Optional[str] = None
    available_qty: Optional[int] = None


class CartOut(BaseModel):
    items: List[CartItemOut]
    total_amount_vnd: int


class CheckoutRequest(BaseModel):
    fulfillment: str = Field(pattern="^(DELIVERY|PICKUP)$")
    payment_method: str = Field(pattern="^(SANDBOX|COD|STORE)$")
    address_id: Optional[str] = None
    cart_item_ids: Optional[List[str]] = None
    # docs/05 §1: server computes all amounts/status; ignore any client-sent
    # total/status fields (they are not declared, so they are dropped).


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    method: str
    amount_vnd: int
    status: str
    requires_review: bool
    paid_at: Optional[datetime] = None
    refunded_at: Optional[datetime] = None


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    variant_id: str
    quantity: int
    unit_price_snapshot_vnd: int
    product_name_snapshot: str
    variant_name_snapshot: str
    sku_snapshot: str


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_code: str
    source: str
    fulfillment: str
    status: str
    recipient_name_snapshot: Optional[str] = None
    phone_snapshot: Optional[str] = None
    address_snapshot: Optional[str] = None
    subtotal_vnd: int
    shipping_fee_vnd: int
    total_amount_vnd: int
    payment_deadline_at: Optional[datetime] = None
    pickup_deadline_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None
    dispatched_at: Optional[datetime] = None
    carrier: Optional[str] = None
    tracking_code: Optional[str] = None
    shipped_at: Optional[datetime] = None
    tracking_url: Optional[str] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None
    created_at: datetime
    items: List[OrderItemOut] = []
    payment: Optional[PaymentOut] = None

    @model_validator(mode="after")
    def _populate_tracking_url(self) -> "OrderOut":
        if self.tracking_url is None:
            self.tracking_url = build_tracking_url(self.carrier, self.tracking_code)
        return self


class OrderListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_code: str
    source: str
    fulfillment: str
    status: str
    shipping_fee_vnd: int = 0
    total_amount_vnd: int
    carrier: Optional[str] = None
    tracking_code: Optional[str] = None
    shipped_at: Optional[datetime] = None
    created_at: datetime
    items: List[OrderItemOut] = []
    payment: Optional[PaymentOut] = None


class CheckoutResponse(BaseModel):
    order: OrderOut
    next_action: str = Field(pattern="^(PAY_ONLINE|AWAIT_FULFILLMENT)$")


class CancelRequest(BaseModel):
    reason: Optional[str] = None


class PaymentAttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    provider: str
    merchant_txn_ref: str
    status: str
    created_at: datetime


class PaymentAttemptStart(BaseModel):
    attempt_id: str
    payment_url: str
    expires_at: Optional[str] = None


class SimulatedPaymentResult(BaseModel):
    outcome: Literal["SUCCESS", "FAILED", "CANCELLED"]


class PaymentOverview(BaseModel):
    payment: PaymentOut
    attempts: List[PaymentAttemptOut]


class CompleteRequest(BaseModel):
    payment_collected: Optional[bool] = None


class DispatchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    carrier: str = Field(min_length=1, max_length=64)
    tracking_code: str = Field(min_length=1, max_length=128)


class ShippingQuoteOut(BaseModel):
    fee_vnd: int
    subtotal_vnd: int
    total_vnd: int
    rule_id: Optional[str] = None
    rule_name: Optional[str] = None
    free_threshold_vnd: Optional[int] = None
    waived_free_shipping: bool = False
    province_code: Optional[str] = None


class ShippingRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    province_code: Optional[str] = None
    base_fee_vnd: int
    free_threshold_vnd: Optional[int] = None
    per_item_fee_vnd: int
    active: bool
    priority: int
    version: int
    created_at: datetime
    updated_at: Optional[datetime] = None


class ShippingRuleInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=150)
    province_code: Optional[str] = Field(default=None, max_length=32)
    base_fee_vnd: int = Field(ge=0)
    free_threshold_vnd: Optional[int] = Field(default=None, ge=0)
    per_item_fee_vnd: int = Field(default=0, ge=0)
    active: bool = True
    priority: int = 0


class ShippingRulePatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    province_code: Optional[str] = Field(default=None, max_length=32)
    base_fee_vnd: Optional[int] = Field(default=None, ge=0)
    free_threshold_vnd: Optional[int] = Field(default=None, ge=0)
    per_item_fee_vnd: Optional[int] = Field(default=None, ge=0)
    active: Optional[bool] = None
    priority: Optional[int] = None
    version: Optional[int] = Field(default=None, ge=1)


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    description: str


class StaffRoleOut(BaseModel):
    id: str
    code: str
    name: str
    description: Optional[str] = None
    permissions: List[str] = []


class RbacOverviewOut(BaseModel):
    roles: List[StaffRoleOut]
    permissions: List[PermissionOut]


class CounterOrderInput(BaseModel):
    items: List[CartItemInput] = Field(min_length=1)
    payment_collected: bool = True


class InventoryItemOut(BaseModel):
    variant_id: str
    sku: str
    on_hand_qty: int
    held_qty: int
    available_qty: int
    product_name: Optional[str] = None
    variant_name: Optional[str] = None


class ReceiptItemInput(BaseModel):
    variant_id: str
    quantity: int = Field(ge=1)


class ReceiptInput(BaseModel):
    items: List[ReceiptItemInput] = Field(min_length=1)


class StockReceiptOut(BaseModel):
    id: str
    receipt_code: str
    status: str
    staff_id: str
    items: List[ReceiptItemInput]
    confirmed_at: Optional[datetime] = None


class AdjustmentInput(BaseModel):
    quantity_delta: int
    reason: str = Field(min_length=3)


class StockAdjustmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    variant_id: str
    quantity_delta: int
    reason: str
    qty_before: Optional[int]
    qty_after: Optional[int]
    admin_id: str
    created_at: datetime


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    variant_id: str
    delta: int
    reason: str
    ref_type: Optional[str] = None
    ref_id: Optional[str] = None
    on_hand_after: int
    actor_user_id: Optional[str] = None
    created_at: datetime


class LowStockItemOut(BaseModel):
    variant_id: str
    sku: str
    variant_name: str
    product_name: str
    on_hand_qty: int
    held_qty: int
    available_qty: int
    threshold: int


class VariantLookupOut(BaseModel):
    variant_id: str
    product_id: str
    product_name: str
    variant_name: str
    sku: str
    barcode: Optional[str] = None
    price_vnd: int
    available_qty: int
    status: str
    image_url: Optional[str] = None


class AdminUserInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str
    phone: Optional[str] = None
    password: str = Field(min_length=10, max_length=256)
    role: str = Field(pattern="^(STAFF|CUSTOMER)$")
    staff_role_id: Optional[str] = None


class AdminUserPatch(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(ACTIVE|LOCKED)$")
    staff_role_id: Optional[str] = None


class RevenueReport(BaseModel):
    from_date: Optional[str]
    to_date: Optional[str]
    total_revenue_vnd: int
    completed_paid_orders: int
    by_source: Dict[str, int]
    series: List[dict]


class TopProductItem(BaseModel):
    variant_id: str
    sku: str
    product_name: str
    variant_name: str
    qty_sold: int
    revenue_vnd: int


class TopProductsReport(BaseModel):
    from_date: Optional[str]
    to_date: Optional[str]
    sort_by: str
    items: List[TopProductItem]


class PaymentAck(BaseModel):
    RspCode: str
    Message: str


class ErrorLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    level: str
    logger_name: str
    error_code: Optional[str] = None
    message: str
    http_method: Optional[str] = None
    request_path: Optional[str] = None
    status_code: Optional[int] = None
    user_id: Optional[str] = None
    request_id: Optional[str] = None
    traceback: Optional[str] = None
    details_json: Optional[str] = None
    created_at: datetime


class PaymentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    payment_attempt_id: Optional[str] = None
    provider: str
    event_type: str
    txn_ref: Optional[str] = None
    provider_txn_id: Optional[str] = None
    response_code: Optional[str] = None
    transaction_status: Optional[str] = None
    payload_json: Optional[str] = None
    signature_valid: bool
    created_at: datetime


class PaymentReviewItem(BaseModel):
    order: OrderOut
    payment: PaymentOut
    attempts: List[PaymentAttemptOut]
    events: List[PaymentEventOut]


class PaymentReviewResolveRequest(BaseModel):
    action: str = Field(pattern="^(CONFIRM_PAID|CANCEL_AND_REFUND|MARK_FAILED)$")
    note: str = Field(min_length=10, max_length=1000)


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor_user_id: Optional[str] = None
    actor_role: Optional[str] = None
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    before_json: Optional[str] = None
    after_json: Optional[str] = None
    ip: Optional[str] = None
    request_id: Optional[str] = None
    created_at: datetime
