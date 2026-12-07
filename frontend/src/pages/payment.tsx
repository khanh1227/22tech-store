import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Check, X, BarChart3 } from "lucide-react";
import { Alert, Button, Card, PageHeader } from "../components";
import { useOrderQuery } from "../api/orders";
import { useOrderPaymentQuery, useSimulatedPaymentMutation } from "../api/payments";
import { formatVnd } from "../lib/formatters";
import { Spinner } from "./shared";

const uuidPattern = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i;
const simulationOutcomes = [
  ["SUCCESS", "Giả lập thành công"],
  ["FAILED", "Giả lập thất bại"],
  ["CANCELLED", "Hủy giao dịch giả lập"],
] as const;

export function SimulatedPaymentPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const orderParam = params.get("order") ?? "";
  const attemptParam = params.get("attempt") ?? "";
  const orderId = uuidPattern.test(orderParam) ? orderParam : "";
  const attemptId = uuidPattern.test(attemptParam) ? attemptParam : "";
  const payment = useOrderPaymentQuery(orderId, !!attemptId);
  const simulation = useSimulatedPaymentMutation(orderId, attemptId);
  const attempt = payment.data?.attempts.find((item) => item.id === attemptId && item.provider === "SIMULATED_VNPAY");
  const canSimulate = attempt?.status === "PENDING" && !payment.data?.payment.requires_review;

  async function submit(outcome: typeof simulationOutcomes[number][0]) {
    if (!canSimulate || !attempt || simulation.isPending) return;
    try {
      await simulation.mutateAsync(outcome);
      navigate(`/payment-result?${new URLSearchParams({ order: orderId, txn: attempt.merchant_txn_ref })}`, { replace: true });
    } catch {
      // The mutation error is shown next to the simulator controls.
    }
  }

  return (
    <div className="page" style={{ maxWidth: 640, margin: "2rem auto" }}>
      <PageHeader title="Giả lập thanh toán VNPAY" />
      <Card className="stack">
        <Alert kind="info">Môi trường kiểm thử. Các thao tác tại đây không thu tiền.</Alert>
        {payment.isLoading ? <Spinner /> : canSimulate && payment.data ? (
          <>
            <div className="cart-summary-row">
              <span>Số tiền của đơn hàng</span>
              <strong>{formatVnd(payment.data.payment.amount_vnd)}</strong>
            </div>
            <div className="simulation-actions">
              {simulationOutcomes.map(([outcome, label]) => (
                <Button key={outcome} variant={outcome === "SUCCESS" ? "primary" : "outline"}
                  disabled={simulation.isPending} onClick={() => void submit(outcome)}>
                  {label}
                </Button>
              ))}
            </div>
          </>
        ) : (
          <Alert>Lượt thanh toán giả lập không còn khả dụng. Hãy kiểm tra trạng thái đơn hàng.</Alert>
        )}
        {simulation.isError && <Alert>{simulation.error.message}</Alert>}
        <Link to={orderId ? `/orders/${orderId}` : "/orders"}>Quay lại đơn hàng</Link>
      </Card>
    </div>
  );
}

export function PaymentResultPage() {
  const [params] = useSearchParams();
  const txn = params.get("txn");
  const orderParam = params.get("order") ?? "";
  const orderId = uuidPattern.test(orderParam) ? orderParam : "";
  const { data: order, isLoading } = useOrderQuery(orderId);
  const { data: payment } = useOrderPaymentQuery(orderId, !!order && !!txn && order.status === "PENDING_PAYMENT");
  const failed = payment?.attempts.some((attempt) => attempt.merchant_txn_ref === txn && attempt.status === "FAILED");
  const paid = order?.payment?.status === "PAID";
  const cancelled = order?.status === "CANCELLED";

  return (
    <div className="page" style={{ maxWidth: 480, margin: "2rem auto" }}>
      <div style={{ textAlign: "center", padding: "2rem" }}>
        <div style={{ fontSize: "2rem", marginBottom: "1rem", display: "flex", justifyContent: "center" }}>
          {paid ? (
            <Check size={48} style={{ color: "var(--ok)" }} />
          ) : cancelled ? (
            <X size={48} style={{ color: "var(--danger)" }} />
          ) : (
            <BarChart3 size={48} style={{ color: "var(--muted)" }} />
          )}
        </div>
        <h1 style={{ marginBottom: "0.5rem" }}>Kết quả thanh toán</h1>
        {isLoading ? <Spinner /> : paid ? (
          <Alert kind="success">Đã xác nhận thanh toán.</Alert>
        ) : cancelled ? (
          <Alert kind="warning">Đơn hàng đã hủy. Xem chi tiết đơn để biết lý do.</Alert>
        ) : order?.payment?.requires_review ? (
          <Alert kind="warning">Giao dịch đang được đối soát.</Alert>
        ) : failed ? (
          <Alert kind="warning">Giao dịch chưa hoàn tất. Bạn có thể thử thanh toán lại hoặc hủy đơn hàng.</Alert>
        ) : (
          <Alert kind="info">Chưa có xác nhận thanh toán. Hãy xem chi tiết đơn để theo dõi trạng thái.</Alert>
        )}
        {txn ? (
          <p className="muted" style={{ marginTop: "0.75rem" }}>
            Giao dịch: <code>{txn}</code>
          </p>
        ) : null}
        <Link to={orderId ? `/orders/${orderId}` : "/orders"} className="btn btn-primary" style={{ marginTop: "1rem" }}>
          {orderId ? "Xem chi tiết đơn" : "Xem đơn hàng"}
        </Link>
      </div>
    </div>
  );
}
