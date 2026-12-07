// Shared formatting helpers (extracted from lib/auth.tsx and App.tsx usage).
import type { OrderStatus } from "./types";

export function formatVnd(n: number | null | undefined): string {
  if (n == null) return "—";
  return `${n.toLocaleString("vi-VN")} ₫`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("vi-VN");
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "Đang xử lý…";
  return new Date(iso).toLocaleString("vi-VN");
}

const ORDER_STATUS_LABEL: Record<string, string> = {
  PENDING_PAYMENT: "Chờ thanh toán",
  PENDING_FULFILLMENT: "Chờ xử lý",
  IN_DELIVERY: "Đang giao",
  READY_FOR_PICKUP: "Sẵn sàng nhận",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
};

export function orderStatusLabel(s: OrderStatus | string): string {
  return ORDER_STATUS_LABEL[s] ?? s;
}

export function itemStatusLabel(s: string, mode: "product" | "generic" = "generic"): string {
  if (mode === "product") {
    if (s === "ACTIVE") return "Đang bán";
    if (s === "INACTIVE") return "Ngừng bán";
    return s;
  }
  if (s === "ACTIVE") return "Hoạt động";
  if (s === "INACTIVE") return "Đã ẩn";
  return s;
}

const USER_STATUS_LABEL: Record<string, string> = {
  ACTIVE: "Hoạt động",
  LOCKED: "Đã khóa",
};

export function userStatusLabel(s: string): string {
  return USER_STATUS_LABEL[s] ?? s;
}

const USER_ROLE_LABEL: Record<string, string> = {
  ADMIN: "Quản trị viên",
  STAFF: "Nhân viên",
  CUSTOMER: "Khách hàng",
};

export function userRoleLabel(role: string): string {
  return USER_ROLE_LABEL[role] ?? role;
}

const STAFF_ROLE_CODE_LABEL: Record<string, string> = {
  MANAGER: "Quản lý cửa hàng",
  CASHIER: "Thu ngân",
  WAREHOUSE: "Thủ kho",
};

export function staffRoleLabel(code: string | null | undefined): string {
  const c = code ?? "MANAGER";
  return STAFF_ROLE_CODE_LABEL[c] ?? c;
}

const RECEIPT_STATUS_LABEL: Record<string, string> = {
  DRAFT: "Nháp",
  CONFIRMED: "Đã xác nhận",
};

export function receiptStatusLabel(s: string): string {
  return RECEIPT_STATUS_LABEL[s] ?? s;
}

const STOCK_MOVEMENT_REASON_LABEL: Record<string, string> = {
  RECEIPT: "Nhập kho",
  SALE: "Xuất bán",
  COUNTER_SALE: "Bán tại quầy",
  ADJUSTMENT: "Điều chỉnh",
};

export function stockMovementReasonLabel(reason: string): string {
  return STOCK_MOVEMENT_REASON_LABEL[reason] ?? reason;
}

const ORDER_SOURCE_LABEL: Record<string, string> = {
  ONLINE: "Online",
  COUNTER: "Tại quầy",
};

export function orderSourceLabel(s: string): string {
  return ORDER_SOURCE_LABEL[s] ?? s;
}

const FULFILLMENT_LABEL: Record<string, string> = {
  DELIVERY: "Giao tận nơi",
  PICKUP: "Nhận tại quầy",
  COUNTER: "Tại quầy",
};

export function fulfillmentLabel(s: string): string {
  return FULFILLMENT_LABEL[s] ?? s;
}

const PAYMENT_METHOD_LABEL: Record<string, string> = {
  SANDBOX: "VNPAY",
  COD: "Thanh toán khi nhận (COD)",
  STORE: "Tại quầy",
};

export function paymentMethodLabel(m: string | null | undefined): string {
  if (!m) return "—";
  return PAYMENT_METHOD_LABEL[m] ?? m;
}

const PAYMENT_STATUS_LABEL: Record<string, string> = {
  UNPAID: "Chưa thanh toán",
  PAID: "Đã thanh toán",
  REFUNDED: "Đã hoàn tiền",
};

export function paymentStatusLabel(s: string | null | undefined): string {
  if (!s) return "—";
  return PAYMENT_STATUS_LABEL[s] ?? s;
}

const ATTEMPT_STATUS_LABEL: Record<string, string> = {
  PENDING: "Đang xử lý",
  SUCCESS: "Thành công",
  FAILED: "Thất bại",
};

export function attemptStatusLabel(s: string): string {
  return ATTEMPT_STATUS_LABEL[s] ?? s;
}

const PAYMENT_EVENT_TYPE_LABEL: Record<string, string> = {
  IPN: "Thông báo cổng thanh toán (IPN)",
  RETURN: "Chuyển hướng trả về",
  QUERYDR: "Truy vấn giao dịch",
  REFUND: "Hoàn tiền",
};

export function paymentEventTypeLabel(t: string): string {
  return PAYMENT_EVENT_TYPE_LABEL[t] ?? t;
}
