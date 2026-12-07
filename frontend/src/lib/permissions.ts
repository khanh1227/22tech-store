import type { User } from "./types";

export const routePermissions: Record<string, string> = {
  "/staff/orders": "orders.view",
  "/staff/orders/:id": "orders.view",
  "/staff/counter-sale": "orders.counter_sale",
  "/staff/inventory": "inventory.view",
  "/staff/receipts": "inventory.receipts",
  "/staff/receipts/new": "inventory.receipts",
  "/staff/receipts/:id": "inventory.receipts",
  "/admin/inventory/adjustments": "inventory.adjust",
  "/admin/reports": "reports.view",
  "/admin/payments/review": "payments.review",
};

export function hasPermission(user: User | null | undefined, permission: string) {
  return user?.role === "ADMIN" || (user?.permissions?.includes(permission) ?? false);
}
