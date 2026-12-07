import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { hasPermission } from "../lib/permissions";
import { Link } from "react-router-dom";
import { Check, FileText, Truck, Flag } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useStaffOrderActions, useStaffOrderQuery } from "../api/staff";
import { useFeatures } from "../api/features";
import { COUNTER_DISABLED_MESSAGE, DisabledFeature } from "../disabledFeature";
import { api } from "../lib/api";
import { useToast } from "../lib/toast";
import { Button, Alert, Card, FormField, Modal, PageHeader, useConfirm } from "../components";
import {
  formatVnd,
  fulfillmentLabel,
  orderSourceLabel,
  orderStatusLabel,
  paymentMethodLabel,
  paymentStatusLabel,
} from "../lib/formatters";
import { Spinner, usePathParam } from "./shared";
import { StaffLayout } from "./staff_layout";

const shipmentSchema = z.object({
  carrier: z.string().trim().min(1, "Nhập đơn vị vận chuyển").max(64),
  tracking_code: z.string().trim().min(1, "Nhập mã vận đơn").max(128),
});

export function StaffOrderDetailPage() {
  const { token, user } = useAuth();
  const canFulfill = hasPermission(user, "orders.fulfill");
  const [dispatchOpen, setDispatchOpen] = useState(false);
  const [collectedOrderId, setCollectedOrderId] = useState<string>();
  const shipment = useForm<z.infer<typeof shipmentSchema>>({
    resolver: zodResolver(shipmentSchema),
    defaultValues: { carrier: "", tracking_code: "" },
  });
  const { push } = useToast();
  const confirmModal = useConfirm();
  const id = usePathParam("id");
  const { data: o, isLoading } = useStaffOrderQuery(id);
  const { data: features } = useFeatures();
  const actions = useStaffOrderActions(id);

  async function doAction(fn: () => Promise<unknown>, successMsg: string) {
    try {
      await fn();
      push("success", successMsg);
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  const collectStore = o?.fulfillment === "PICKUP" && o.payment?.method === "STORE" && o.payment.status === "UNPAID";
  const storeBlocked = collectStore && !features?.pay_at_store;
  const storeCollected = collectedOrderId === id;
  const storeControl = (
    <label className="store-payment-control">
      <input type="checkbox" disabled={storeBlocked} checked={!storeBlocked && storeCollected}
        onChange={(event) => setCollectedOrderId(event.target.checked ? id : undefined)} />
      Đã thu tiền
    </label>
  );

  async function openReceipt(orderId: string) {
    if (!token) return;
    try {
      const htmlText = await api.staffOrderReceiptHtml(token, orderId);
      const blob = new Blob([htmlText], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  return (
    <StaffLayout activePath="/staff/orders">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title={o ? `Đơn ${o.order_code}` : "…"}
          crumbs={[{ label: "Đơn hàng", to: "/staff/orders" }, { label: o?.order_code ?? "" }]}
        />
        {isLoading ? <Spinner /> : null}
        {o ? (
          <div>
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", marginBottom: "1rem" }}>
              <span className={`badge-status ${o.status}`}>{orderStatusLabel(o.status)}</span>
              <span className="muted">
                Nguồn: {orderSourceLabel(o.source)} · Nhận: {fulfillmentLabel(o.fulfillment)}
              </span>
            </div>

            <div className="table-wrap">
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
                        {it.product_name_snapshot}{" "}
                        <span className="muted">{it.variant_name_snapshot}</span>
                      </td>
                      <td>{it.quantity}</td>
                      <td>{formatVnd(it.unit_price_snapshot_vnd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {o.address_snapshot ? (
              <Card style={{ marginTop: "var(--sp-3)" }}>
                <div className="muted" style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                  Địa chỉ giao hàng
                </div>
                <div>{o.address_snapshot}</div>
              </Card>
            ) : null}

            <div
              style={{
                marginTop: "1rem",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "0.5rem",
              }}
            >
              <div>
                <strong style={{ fontSize: "1.1rem" }}>{formatVnd(o.total_amount_vnd)}</strong>
                <div className="muted">
                  Tạm tính: {formatVnd(o.subtotal_vnd)} · Phí vận chuyển: {formatVnd(o.shipping_fee_vnd)} ·{" "}
                  {paymentMethodLabel(o.payment?.method)} ({paymentStatusLabel(o.payment?.status)})
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                {hasPermission(user, "orders.receipt") && (
                  o.source === "COUNTER" && !features?.counter_sale
                    ? <DisabledFeature note={COUNTER_DISABLED_MESSAGE}><Button variant="secondary" disabled><FileText size={16} /> In hoá đơn</Button></DisabledFeature>
                    : <Button variant="secondary" onClick={() => void openReceipt(o.id)}><FileText size={16} /> In hoá đơn</Button>
                )}
                {hasPermission(user, "orders.dispatch") && o.fulfillment === "DELIVERY" && o.status === "PENDING_FULFILLMENT" ? (
                  <Button
                    variant="primary"
                    disabled={actions.dispatch.isPending}
                    onClick={() => { actions.dispatch.reset(); setDispatchOpen(true); }}
                  >
                    <Truck size={16} /> Giao hàng
                  </Button>
                ) : null}
                {canFulfill && o.fulfillment === "PICKUP" && o.status === "PENDING_FULFILLMENT" ? (
                  <Button
                    variant="primary"
                    disabled={actions.markReady.isPending}
                    onClick={() =>
                      void doAction(() => actions.markReady.mutateAsync(), "Đã đánh dấu sẵn sàng.")
                    }
                  >
                    <Check size={16} /> Sẵn sàng nhận
                  </Button>
                ) : null}
                {canFulfill && ((o.fulfillment === "DELIVERY" && o.status === "IN_DELIVERY") ||
                (o.fulfillment === "PICKUP" && o.status === "READY_FOR_PICKUP")) ? (
                  <>
                    {collectStore && (storeBlocked ? <DisabledFeature>{storeControl}</DisabledFeature> : storeControl)}
                    <Button
                      variant="primary"
                      disabled={actions.complete.isPending || (collectStore && (storeBlocked || !storeCollected))}
                      onClick={() => {
                        if (collectStore) {
                          void doAction(
                            () => actions.complete.mutateAsync(storeCollected),
                            "Hoàn tất đơn hàng.",
                          );
                        } else if (o.payment?.method === "COD") {
                          confirmModal.request("Xác nhận đã thu tiền (COD) từ khách hàng?", () => {
                            void doAction(
                              () => actions.complete.mutateAsync(true),
                              "Hoàn tất đơn hàng.",
                            );
                          });
                        } else {
                          void doAction(
                            () => actions.complete.mutateAsync(undefined),
                            "Hoàn tất đơn hàng.",
                          );
                        }
                      }}
                    >
                      <Flag size={16} /> Hoàn tất
                    </Button>
                  </>
                ) : null}
                {canFulfill && o.fulfillment === "PICKUP" && o.status === "READY_FOR_PICKUP" ? (
                  <Button
                    variant="danger"
                    disabled={actions.cancelOverdue.isPending}
                    onClick={() =>
                      void doAction(
                        () => actions.cancelOverdue.mutateAsync(),
                        "Đã hủy đơn (quá hạn).",
                      )
                    }
                  >
                    Hủy (quá hạn)
                  </Button>
                ) : null}
              </div>
            </div>

            {o.carrier && o.tracking_code && <p>Vận đơn {o.carrier} · {o.tracking_code}</p>}
            <Modal open={dispatchOpen} onClose={() => setDispatchOpen(false)} title="Bàn giao đơn vận chuyển">
              <form onSubmit={shipment.handleSubmit((values) => actions.dispatch.mutate(values, {
                onSuccess: () => {
                  push("success", "Đã bàn giao đơn vận chuyển.");
                  shipment.reset();
                  setDispatchOpen(false);
                },
              }))}>
                <FormField label="Đơn vị vận chuyển" error={shipment.formState.errors.carrier?.message}>
                  <input {...shipment.register("carrier")} />
                </FormField>
                <FormField label="Mã vận đơn" error={shipment.formState.errors.tracking_code?.message}>
                  <input {...shipment.register("tracking_code")} />
                </FormField>
                {actions.dispatch.error && <Alert>{actions.dispatch.error.message}</Alert>}
                <Button type="submit" disabled={actions.dispatch.isPending}>Xác nhận bàn giao</Button>
              </form>
            </Modal>
            {o.payment?.requires_review ? (
              <Alert kind="warning">
                Thanh toán đang chờ đối soát thủ công.
              </Alert>
            ) : null}
          </div>
        ) : null}
      </div>
      {confirmModal.node}
    </StaffLayout>
  );
}
