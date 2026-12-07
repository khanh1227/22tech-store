import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Check, RefreshCw } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminPaymentReviewsQuery,
  useAdminResolvePaymentReviewMutation,
} from "../api/admin";
import { AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { useToast } from "../lib/toast";
import {
  Alert,
  Button,
  Card,
  Chip,
  FormField,
  Modal,
  PageHeader,
} from "../components";
import {
  attemptStatusLabel,
  formatVnd,
  orderStatusLabel,
  paymentEventTypeLabel,
  paymentMethodLabel,
  paymentStatusLabel,
} from "../lib/formatters";
import { EmptyState, Spinner } from "./shared";
import type { PaymentReviewItem, ReviewResolutionAction } from "../lib/types";

const ACTION_LABELS: Record<ReviewResolutionAction, string> = {
  CONFIRM_PAID: "Xác nhận đã nhận tiền",
  CANCEL_AND_REFUND: "Hủy đơn & hoàn tiền thủ công",
  MARK_FAILED: "Đánh dấu giao dịch thất bại",
};

export function AdminPaymentReviewsPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const { page, setPage } = useAdminListFilters();
  const pageSize = 20;
  const [selected, setSelected] = useState<PaymentReviewItem | null>(null);
  const [action, setAction] = useState<ReviewResolutionAction>("CANCEL_AND_REFUND");
  const [note, setNote] = useState("");

  const { data, isLoading, error, refetch } = useAdminPaymentReviewsQuery(page, pageSize);
  const resolveMutation = useAdminResolvePaymentReviewMutation();

  if (!token) {
    return (
      <div className="page">
        <Alert kind="info">
          Vui lòng <Link to="/login">đăng nhập</Link>.
        </Alert>
      </div>
    );
  }

  const items = data?.items ?? [];
  const total = data?.total ?? 0;

  function openResolveModal(item: PaymentReviewItem) {
    const canConfirmPaid =
      item.order.status !== "CANCELLED" &&
      item.order.status !== "COMPLETED" &&
      item.payment.status !== "REFUNDED";
    setSelected(item);
    setAction(canConfirmPaid ? "CONFIRM_PAID" : "CANCEL_AND_REFUND");
    setNote("");
  }

  async function submitResolve() {
    if (!token || !selected) return;
    if (note.trim().length < 10) {
      push("error", "Ghi chú xử lý phải có ít nhất 10 ký tự.");
      return;
    }
    try {
      await resolveMutation.mutateAsync({
        paymentId: selected.payment.id,
        action,
        note: note.trim(),
      });
      push("success", "Đã xử lý giao dịch cần kiểm tra.");
      setSelected(null);
      setNote("");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  return (
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader
        title="Thanh toán cần kiểm tra"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Thanh toán cần kiểm tra" }]}
        subtitle={`${total} thanh toán đang chờ xử lý thủ công`}
        action={
          <Button variant="secondary" onClick={() => void refetch()}>
            <RefreshCw size={14} /> Làm mới
          </Button>
        }
      />

      {error ? <Alert kind="error">{(error as Error).message}</Alert> : null}

      {isLoading ? (
        <Spinner />
      ) : items.length === 0 ? (
        <EmptyState
          text="Hiện không có thanh toán nào cần kiểm tra."
          icon={<Check size={32} />}
        />
      ) : (
        <Card>
          <div style={{ overflowX: "auto" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Mã đơn</th>
                  <th>Trạng thái đơn</th>
                  <th>Thanh toán</th>
                  <th>Số tiền</th>
                  <th>Lượt thử / Sự kiện</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.payment.id}>
                    <td>
                      <code>{item.order.order_code}</code>
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        {new Date(item.order.created_at).toLocaleString("vi-VN")}
                      </div>
                    </td>
                    <td>
                      <span className={`badge-status ${item.order.status}`}>
                        {orderStatusLabel(item.order.status)}
                      </span>
                    </td>
                    <td>
                      <Chip tone="warn">{paymentStatusLabel(item.payment.status)}</Chip>
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        {paymentMethodLabel(item.payment.method)}
                      </div>
                    </td>
                    <td>
                      <strong>{formatVnd(item.payment.amount_vnd)}</strong>
                    </td>
                    <td style={{ fontSize: "0.85rem" }}>
                      {item.attempts.length} lượt thử · {item.events.length} sự kiện
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <Button
                        variant="primary"
                        style={{ fontSize: "0.82rem", padding: "0.35rem 0.7rem" }}
                        onClick={() => openResolveModal(item)}
                      >
                        <AlertTriangle size={14} /> Xem &amp; Xử lý
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <AdminPagination page={page} pageSize={pageSize} total={total} onPageChange={setPage} />
        </Card>
      )}

      <Modal
        open={!!selected}
        onClose={() => setSelected(null)}
        title={selected ? `Xử lý đơn ${selected.order.order_code}` : ""}
        wide
        footer={
          selected ? (
            <>
              <Button variant="secondary" onClick={() => setSelected(null)} disabled={resolveMutation.isPending}>
                Đóng
              </Button>
              <Button
                variant="primary"
                onClick={() => void submitResolve()}
                disabled={resolveMutation.isPending || note.trim().length < 10}
              >
                {resolveMutation.isPending ? "Đang xử lý…" : "Xác nhận xử lý"}
              </Button>
            </>
          ) : null
        }
      >
        {selected ? (
          <div className="stack">
            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
              <span className={`badge-status ${selected.order.status}`}>
                {orderStatusLabel(selected.order.status)}
              </span>
              <Chip tone="warn">Thanh toán: {paymentStatusLabel(selected.payment.status)}</Chip>
              <strong>{formatVnd(selected.payment.amount_vnd)}</strong>
            </div>

            <div>
              <strong>Lượt giao dịch ({selected.attempts.length})</strong>
              <table className="table" style={{ marginTop: "0.4rem" }}>
                <thead>
                  <tr>
                    <th>Mã giao dịch</th>
                    <th>Trạng thái</th>
                    <th>Thời gian</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.attempts.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <code>{a.merchant_txn_ref}</code>
                      </td>
                      <td>
                        <span className={`badge-status ${a.status}`}>
                          {attemptStatusLabel(a.status)}
                        </span>
                      </td>
                      <td className="muted" style={{ fontSize: "0.82rem" }}>
                        {new Date(a.created_at).toLocaleString("vi-VN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div>
              <strong>Sự kiện gateway ({selected.events.length})</strong>
              {selected.events.length === 0 ? (
                <p className="muted" style={{ fontSize: "0.85rem" }}>
                  Chưa có sự kiện IPN/QueryDR nào được ghi nhận.
                </p>
              ) : (
                <div style={{ maxHeight: 180, overflowY: "auto", marginTop: "0.4rem" }}>
                  {selected.events.map((ev) => (
                    <div
                      key={ev.id}
                      style={{
                        padding: "0.5rem",
                        marginBottom: "0.4rem",
                        border: "1px solid var(--border)",
                        borderRadius: 6,
                        fontSize: "0.8rem",
                      }}
                    >
                      <div>
                        <strong>{paymentEventTypeLabel(ev.event_type)}</strong> · Mã GD: <code>{ev.txn_ref ?? "—"}</code> ·
                        Mã phản hồi: <code>{ev.response_code ?? "—"}</code> · Trạng thái GD:{" "}
                        <code>{ev.transaction_status ?? "—"}</code> · Chữ ký:{" "}
                        {ev.signature_valid ? "Hợp lệ" : "Không hợp lệ"}
                      </div>
                      {ev.payload_json ? (
                        <pre style={{ margin: "0.3rem 0 0", fontSize: "0.74rem", overflowX: "auto" }}>
                          {ev.payload_json}
                        </pre>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <FormField label="Hành động xử lý">
              <select
                value={action}
                onChange={(e) => setAction(e.target.value as ReviewResolutionAction)}
              >
                {(Object.keys(ACTION_LABELS) as ReviewResolutionAction[]).map((k) => (
                  <option key={k} value={k}>
                    {ACTION_LABELS[k]}
                  </option>
                ))}
              </select>
            </FormField>

            <FormField label="Ghi chú kiểm tra (bắt buộc, tối thiểu 10 ký tự)">
              <textarea
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Mô tả bằng chứng đối soát từ cổng VNPAY hoặc lý do hoàn tiền/hủy…"
              />
            </FormField>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
