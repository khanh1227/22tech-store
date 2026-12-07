import type { ReactNode } from "react";
import { formatVnd } from "../lib/formatters";
import type { CartItem } from "../lib/types";

export function CheckoutSidebar({ cart, subtotal, total, shipping, status }: {
  cart: CartItem[];
  subtotal: number;
  total?: number;
  shipping: string;
  status?: ReactNode;
}) {
  return (
    <aside className="checkout-summary" aria-label="Tóm tắt đơn hàng">
      <h3>Tóm tắt đơn hàng</h3>
      {cart.map((item) => (
        <div key={item.id} className="summary-row">
          <span className="muted">{item.variant_name ?? item.sku} × {item.quantity}</span>
          <span>{formatVnd(item.line_total_vnd)}</span>
        </div>
      ))}
      <div className="summary-row">
        <span>Tạm tính</span>
        <span>{formatVnd(subtotal)}</span>
      </div>
      <div className="summary-row">
        <span>Vận chuyển</span>
        <span>{shipping}</span>
      </div>
      <div className="summary-row summary-total">
        <span>Tổng</span>
        <span>{total == null ? "—" : formatVnd(total)}</span>
      </div>
      <div className="checkout-summary-status" aria-live="polite">{status}</div>
    </aside>
  );
}
