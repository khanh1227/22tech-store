// Shared API types re-exported from OpenAPI generated schema (`src/lib/api-schema.d.ts`).
import type { components } from "./api-schema";

type Schemas = components["schemas"];

export type Role = "CUSTOMER" | "STAFF" | "ADMIN";
export type UserStatus = "ACTIVE" | "LOCKED";

export type User = Schemas["UserOut"] & {
  role: Role;
  status: UserStatus;
};

export type AuthToken = Omit<Schemas["AuthTokenOut"], "user"> & {
  user: User;
};

export type AuthRegisterResult = Schemas["AuthRegisterOut"];
export type Address = Schemas["AddressOut"];
export type Category = Schemas["CategoryOut"];

export type SpecValue = {
  definition_id: string;
  code: string;
  name: string;
  unit: string | null;
  value_text: string;
};

export type ProductImage = Schemas["ProductImageOut"];

export type ProductVariant = Omit<Schemas["VariantOut"], "specs"> & {
  specs: SpecValue[] | null;
};

export type Product = Omit<Schemas["ProductOut"], "variants"> & {
  variants: ProductVariant[];
};

export type CartItem = Schemas["CartItemOut"];
export type Cart = Schemas["CartOut"];

export type OrderStatus =
  | "PENDING_PAYMENT"
  | "PENDING_FULFILLMENT"
  | "IN_DELIVERY"
  | "READY_FOR_PICKUP"
  | "COMPLETED"
  | "CANCELLED";

export type OrderItem = Schemas["OrderItemOut"];
export type Payment = Omit<Schemas["PaymentOut"], "method" | "status"> & {
  method: "SANDBOX" | "COD" | "STORE";
  status: "UNPAID" | "PAID" | "REFUNDED";
};

export type Order = Omit<Schemas["OrderOut"], "status" | "source" | "fulfillment" | "payment"> & {
  status: OrderStatus;
  source: "ONLINE" | "COUNTER";
  fulfillment: "DELIVERY" | "PICKUP" | "COUNTER";
  payment?: Payment | null;
};

export type OrderListItem = Omit<
  Schemas["OrderListItem"],
  "status" | "source" | "fulfillment" | "payment"
> & {
  status: OrderStatus;
  source: "ONLINE" | "COUNTER";
  fulfillment: "DELIVERY" | "PICKUP" | "COUNTER";
  payment?: Payment | null;
};

export type InventoryItem = Schemas["InventoryItemOut"];
export type ReceiptItemInput = Schemas["ReceiptItemInput"];
export type StockReceipt = Schemas["StockReceiptOut"];
export type StockAdjustment = Schemas["StockAdjustmentOut"];

export type RevenueReport = Omit<Schemas["RevenueReport"], "series"> & {
  series: { date: string; revenue_vnd: number }[];
};

export type PaymentAttempt = Schemas["PaymentAttemptOut"];
export type PaymentOverview = Omit<Schemas["PaymentOverview"], "payment"> & {
  payment: Payment;
};

export type SpecDefinition = Schemas["SpecDefinitionOut"];

export interface ApiErrorDetail {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
}

export interface ApiError {
  error: {
    code: string;
    message: string;
    details?: unknown;
    request_id?: string;
  };
}

export interface CatalogSpecFacet {
  code: string;
  name: string;
  unit: string | null;
  values: string[];
}

export interface CatalogFacets {
  brands: string[];
  specs: CatalogSpecFacet[];
}

export type ErrorLog = Schemas["ErrorLogOut"];
export type PaymentEvent = Schemas["PaymentEventOut"];

export type ReviewResolutionAction =
  | "CONFIRM_PAID"
  | "CANCEL_AND_REFUND"
  | "MARK_FAILED";

export type PaymentReviewItem = Omit<Schemas["PaymentReviewItem"], "order" | "payment"> & {
  order: Order;
  payment: Payment;
};

export type AuditEvent = Schemas["AuditEventOut"];
export type StockMovement = Schemas["StockMovementOut"];
export type LowStockItem = Schemas["LowStockItemOut"];
export type VariantLookup = Schemas["VariantLookupOut"];
export type ClientErrorPayload = Schemas["ClientErrorReport"];
