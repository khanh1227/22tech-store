import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { CreditCard } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useCancelOrderMutation, useOrderQuery } from "../api/orders";
import { useOrderPaymentQuery, useStartSandboxAttemptMutation } from "../api/payments";
import { useToast } from "../lib/toast";
import { Card, Button, Alert, PageHeader } from "../components";
import {
  formatVnd,
  fulfillmentLabel,
  orderSourceLabel,
  orderStatusLabel,
  paymentMethodLabel,
  paymentStatusLabel,
} from "../lib/formatters";
import { ApiClientError } from "../lib/api";
import { Spinner, usePathParam } from "./shared";

export function OrderDetailPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const id = usePathParam("id");
  const { data: o, isLoading, refetch } = useOrderQuery(id);
  const waitingForPayment = o?.status === "PENDING_PAYMENT" && o.payment?.method === "SANDBOX";
  const { data: payData } = useOrderPaymentQuery(id, waitingForPayment);
  const startSandbox = useStartSandboxAttemptMutation(id);
  const cancelOrder = useCancelOrderMutation(id);
  const [now, setNow] = useState(Date.now);
  const parsedDeadline = Date.parse(o?.payment_deadline_at ?? "");
  const deadline = Number.isFinite(parsedDeadline) ? parsedDeadline : null;
  const expired = waitingForPayment && deadline !== null && now >= deadline;
  const requiresReview = waitingForPayment && o.payment?.requires_review;
  const paymentStatus = o?.payment?.status;
  const hasPaid = Boolean(o?.payment?.paid_at) || paymentStatus === "PAID" || paymentStatus === "REFUNDED";
  const showRefundSupport = o?.status === "CANCELLED" && hasPaid;

  useEffect(() => {
    if (!waitingForPayment || deadline === null) return;
    const timeout = window.setTimeout(() => {
      setNow(Date.now());
      void refetch();
    }, Math.max(0, deadline - Date.now()));
    return () => window.clearTimeout(timeout);
  }, [deadline, refetch, waitingForPayment]);

  async function startPay() {
    if (!token) return;
    try {
      const r = await startSandbox.mutateAsync();
      window.location.href = r.payment_url;
    } catch (e) {
      if (e instanceof ApiClientError && e.code === "GATEWAY_NOT_CONFIGURED") {
        push("error", "VNPAY chưa được cấu hình. Bạn có thể hủy đơn và chọn phương thức khác khi đặt lại.");
      } else {
        push("error", (e as Error).message);
      }
    }
  }

  async function cancel() {
    if (!token) return;
    const message = hasPaid
      ? "Đơn đã thanh toán. Sau khi hủy, bạn có thể liên hệ CSKH 22Tech để được hỗ trợ hoàn tiền. Bạn muốn hủy đơn?"
      : "Xác nhận hủy đơn hàng?";
    if (!confirm(message)) return;
    try {
      await cancelOrder.mutateAsync("Khách hủy đơn");
      push("success", "Đã hủy đơn hàng.");
    } catch (e) {
      if (e instanceof ApiClientError && e.code === "PAYMENT_ATTEMPT_PENDING") {
        push("info", "Đơn đang được đối soát. Vui lòng thử hủy lại sau khi giao dịch được xác minh.");
      } else {
        push("error", (e as Error).message);
      }
    }
  }

  const canCancel =
    (o?.status === "PENDING_PAYMENT" && !expired) ||
    o?.status === "PENDING_FULFILLMENT" ||
    o?.status === "READY_FOR_PICKUP";
  const pendingAttempt = payData?.attempts.some((a) => a.status === "PENDING");

  const timeline: {
    label: string;
    date: string | null;
    state: "done" | "active" | "cancelled" | "pending";
    detail?: string;
  }[] = [];
  if (o) {
    timeline.push({ label: "Đặt hàng", date: o.created_at, state: "done" });
    if (o.payment?.method === "SANDBOX" && (o.status !== "CANCELLED" || o.payment.paid_at)) {
      const paid = o.payment.paid_at || o.payment.status === "PAID";
      let detail = pendingAttempt ? "Đang chờ kết quả VNPAY" : "Chờ thanh toán";
      if (requiresReview) {
        detail = expired ? "Đã hết hạn, đang đối soát" : "Đang đối soát giao dịch";
      } else if (expired) {
        detail = "Đã hết hạn thanh toán";
      }
      timeline.push({
        label: "Thanh toán",
        date: o.payment.paid_at ?? null,
        state: paid ? "done" : expired && !requiresReview ? "pending" : "active",
        detail: paid ? undefined : detail,
      });
    }
    if (o.fulfillment === "DELIVERY") {
      if (o.dispatched_at || o.status === "IN_DELIVERY" || o.status === "COMPLETED") {
        timeline.push({
          label: "Đang giao",
          date: o.dispatched_at ?? null,
          state: o.status === "COMPLETED" ? "done" : o.status === "CANCELLED" ? "cancelled" : "active",
        });
      }
    } else {
      if (o.ready_at || o.status === "READY_FOR_PICKUP" || o.status === "COMPLETED") {
        timeline.push({
          label: "Sẵn sàng nhận",
          date: o.ready_at ?? null,
          state: o.status === "COMPLETED" ? "done" : o.status === "CANCELLED" ? "cancelled" : "active",
        });
      }
    }
    if (o.status === "COMPLETED") timeline.push({ label: "Hoàn tất", date: o.completed_at ?? null, state: "done" });
    if (o.status === "CANCELLED") timeline.push({ label: "Đã hủy", date: o.cancelled_at ?? null, state: "cancelled" });
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">
          Vui lòng <Link to="/login">đăng nhập</Link>.
        </Alert>
      </div>
    );

  return (
    <div className="page">
      <PageHeader
        title={o ? `Đơn ${o.order_code}` : "…"}
        crumbs={[{ label: "Đơn hàng", to: "/orders" }, { label: o?.order_code ?? "" }]}
      />
      {isLoading ? <Spinner /> : null}
      {o ? (
        <div className="order-detail-grid">
          <div>
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", marginBottom: "1rem" }}>
              <span className={`badge-status ${o.status}`}>{orderStatusLabel(o.status)}</span>
              <span className="muted">
                Nguồn: {orderSourceLabel(o.source)} · Nhận hàng: {fulfillmentLabel(o.fulfillment)}
              </span>
            </div>

            <h3 style={{ marginBottom: "0.5rem" }}>Chi tiết sản phẩm</h3>
            <table className="table">
              <thead>
                <tr>
                  <th>Sản phẩm</th>
                  <th>SL</th>
                  <th>Giá</th>
                </tr>
              </thead>
              <tbody>
                {o.items.map((it) => (
                  <tr key={it.id}>
                    <td>
                      {it.product_name_snapshot} <span className="muted">{it.variant_name_snapshot}</span>
                    </td>
                    <td>{it.quantity}</td>
                    <td>{formatVnd(it.unit_price_snapshot_vnd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h3 style={{ margin: "1.5rem 0 0.5rem" }}>Theo dõi đơn</h3>
            <div className="order-timeline">
              {timeline.map((t, i) => (
                <div key={i} className={`timeline-item ${t.state}`}>
                  <div className="timeline-label">{t.label}</div>
                  <div className="timeline-date">
                    {t.date
                      ? new Date(t.date).toLocaleString("vi-VN")
                      : t.detail ?? (t.state === "active" ? "Đang xử lý…" : "—")}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="payment-box">
              <h3 style={{ marginTop: 0 }}>Thanh toán</h3>
              <div className="summary-row">
                <span>Phương thức</span>
                <span>{o.payment?.method === "SANDBOX" ? "VNPAY sandbox" : paymentMethodLabel(o.payment?.method)}</span>
              </div>
              <div className="summary-row">
                <span>Trạng thái</span>
                <span className={`badge-status ${paymentStatus}`}>
                  {paymentStatus === "REFUNDED"
                    ? "Ghi nhận hoàn tiền nội bộ"
                    : paymentStatusLabel(paymentStatus)}
                </span>
              </div>
              <div className="summary-row">
                <span>Số tiền</span>
                <strong>{formatVnd(o.payment?.amount_vnd ?? o.total_amount_vnd)}</strong>
              </div>

              <div style={{ marginTop: "1rem", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                {waitingForPayment && !expired ? (
                  <Button variant="primary" onClick={startPay}
                    disabled={!!requiresReview || startSandbox.isPending || cancelOrder.isPending}>
                    <CreditCard size={16} /> {pendingAttempt ? "Mở lại VNPAY" : "Thanh toán VNPAY"}
                  </Button>
                ) : null}
                {canCancel ? (
                  <Button variant="danger" onClick={cancel} disabled={cancelOrder.isPending || startSandbox.isPending}>
                    Hủy đơn
                  </Button>
                ) : null}
                {showRefundSupport && (
                  <Alert kind="info">
                    <div>
                      <h4 style={{ margin: "0 0 .25rem" }}>Hỗ trợ hoàn tiền</h4>
                      <p style={{ margin: 0 }}>
                        Nếu bạn đã bị trừ tiền, vui lòng liên hệ CSKH 22Tech và cung cấp mã đơn{" "}
                        <strong style={{ whiteSpace: "nowrap" }}>{o.order_code}</strong> để kiểm tra giao dịch và yêu cầu hoàn tiền.
                      </p>
                    </div>
                  </Alert>
                )}
              </div>
            </div>

            {o.fulfillment === "DELIVERY" && (
              <section className="payment-box" aria-label="Vận chuyển">
                <p>Phí vận chuyển {formatVnd(o.shipping_fee_vnd)}</p>
                {o.carrier && o.tracking_code && <p>{o.carrier} · {o.tracking_url
                  ? <a href={o.tracking_url} target="_blank" rel="noreferrer">{o.tracking_code}</a>
                  : o.tracking_code}</p>}
                {o.shipped_at && <p>Bàn giao ngày {new Date(o.shipped_at).toLocaleString("vi-VN")}</p>}
              </section>
            )}
            {o.address_snapshot ? (
              <Card style={{ marginTop: "var(--sp-4)" }}>
                <h3>Địa chỉ nhận</h3>
                <div className="muted">{o.address_snapshot}</div>
              </Card>
            ) : null}

            {o.cancel_reason ? <Alert kind="warning">Lý do hủy: {o.cancel_reason}</Alert> : null}

            {expired && <Alert kind="warning">Đã hết hạn thanh toán VNPAY. Đơn sẽ tự hủy khi xác nhận chưa thanh toán.</Alert>}
            {requiresReview && <Alert kind="warning">Giao dịch đang được đối soát. Trạng thái đơn sẽ cập nhật khi có kết quả xác minh.</Alert>}
            {waitingForPayment && !expired && deadline !== null && (
              <Alert kind="info">Hạn thanh toán VNPAY {new Date(deadline).toLocaleString("vi-VN")}</Alert>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
