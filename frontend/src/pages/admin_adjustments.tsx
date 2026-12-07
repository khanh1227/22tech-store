import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Check, RefreshCw } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import { AdminPagination } from "../components/admin/AdminListControls";
import {
  useAdminAdjustStockMutation,
  useAdminAdjustmentsQuery,
  useAdminAllVariantsQuery,
  useAdminReconcileInventoryMutation,
} from "../api/admin";
import { stockAdjustmentSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { useToast } from "../lib/toast";
import {
  Card,
  Button,
  Alert,
  SectionHeader,
  PageHeader,
  FormField,
} from "../components";
import { EmptyState, Spinner } from "./shared";

type AdjustmentFormValues = z.infer<typeof stockAdjustmentSchema>;

export function AdminAdjustmentsPage() {
  const { token, user } = useAuth();
  const { push } = useToast();
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [variantFilter, setVariantFilter] = useState("");

  const { data: adjustments, isLoading, error } = useAdminAdjustmentsQuery(page, pageSize);
  const { data: variants = [], isLoading: loadingVariants } = useAdminAllVariantsQuery();
  const adjustStock = useAdminAdjustStockMutation();
  const reconcile = useAdminReconcileInventoryMutation();

  const {
    register,
    handleSubmit,
    reset,
    setError,
    setValue,
    watch,
    formState: { errors, isDirty },
  } = useForm<AdjustmentFormValues>({
    resolver: zodResolver(stockAdjustmentSchema),
    defaultValues: { variant_id: "", quantity_delta: 0, reason: "" },
  });
  useAdminUnsavedChanges(isDirty);

  const selectedVariantId = watch("variant_id");
  const quantityDelta = watch("quantity_delta");

  const variantMap = useMemo(
    () => new Map(variants.map((v) => [v.id, v])),
    [variants],
  );
  const selectedVariant = selectedVariantId ? variantMap.get(selectedVariantId) : undefined;
  const projectedStock = selectedVariant
    ? selectedVariant.stock_qty + (Number.isFinite(quantityDelta) ? Number(quantityDelta) : 0)
    : undefined;

  const filteredVariants = useMemo(() => {
    const q = variantFilter.trim().toLowerCase();
    if (!q) return variants;
    return variants.filter((v) => v.label.toLowerCase().includes(q));
  }, [variants, variantFilter]);

  async function onSubmit(values: AdjustmentFormValues) {
    if (!token) return;
    try {
      await adjustStock.mutateAsync({
        variant_id: values.variant_id,
        quantity_delta: values.quantity_delta,
        reason: values.reason,
      });
      push("success", "Đã điều chỉnh tồn kho.");
      reset({ variant_id: "", quantity_delta: 0, reason: "" });
      setPage(1);
    } catch (e) {
      push(
        "error",
        applyServerFieldErrors(e, setError, ["variant_id", "quantity_delta", "reason"]),
      );
    }
  }

  async function handleReconcile() {
    try {
      const res = await reconcile.mutateAsync();
      push(
        res.drift_count > 0 ? "info" : "success",
        res.drift_count > 0
          ? `Đã đối soát và đồng bộ ${res.drift_count} biến thể bị lệch tồn giữ.`
          : "Tồn kho và tồn giữ đang khớp 100%, không có sai lệch.",
      );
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
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader
        title="Điều chỉnh kho"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Điều chỉnh kho" }]}
        subtitle={adjustments ? `${adjustments.total} phiếu điều chỉnh` : undefined}
        action={
          user?.role === "ADMIN" ? (
            <Button
              variant="secondary"
              onClick={() => void handleReconcile()}
              disabled={reconcile.isPending}
              title="Kiểm tra và đồng bộ lại held_qty từ các đặt giữ hàng đang hiệu lực"
            >
              <RefreshCw size={14} /> {reconcile.isPending ? "Đang đối soát…" : "Đối soát tồn giữ"}
            </Button>
          ) : undefined
        }
      />

      <Card style={{ marginBottom: "var(--sp-4)" }}>
        <SectionHeader title="Tạo điều chỉnh tồn kho" />
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <FormField label="Tìm nhanh biến thể (theo tên hoặc SKU)" hint={loadingVariants ? "Đang tải danh sách biến thể…" : `Có ${variants.length} biến thể khả dụng`}>
            <input
              type="search"
              value={variantFilter}
              onChange={(e) => setVariantFilter(e.target.value)}
              placeholder="Gõ tên sản phẩm hoặc mã SKU để lọc danh sách bên dưới…"
            />
          </FormField>
          <div className="form-grid-2" style={{ marginTop: "0.75rem" }}>
            <FormField label="Biến thể *" error={errors.variant_id?.message}>
              <select {...register("variant_id")} disabled={loadingVariants}>
                <option value="">— Chọn biến thể —</option>
                {filteredVariants.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label} — Tồn: {v.stock_qty} (Khả dụng: {v.available_qty})
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Độ lệch (+/-) *" error={errors.quantity_delta?.message}>
              <input
                type="number"
                {...register("quantity_delta", { valueAsNumber: true })}
              />
              <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.4rem", flexWrap: "wrap" }}>
                {[-5, -1, 1, 5].map((delta) => (
                  <Button
                    key={delta}
                    type="button"
                    variant="secondary"
                    style={{ padding: "0.2rem 0.55rem", fontSize: "0.8rem" }}
                    onClick={() => {
                      const next = (Number.isFinite(quantityDelta) ? Number(quantityDelta) : 0) + delta;
                      setValue("quantity_delta", next, { shouldDirty: true, shouldValidate: true });
                    }}
                  >
                    {delta > 0 ? `+${delta}` : delta}
                  </Button>
                ))}
              </div>
            </FormField>
          </div>

          {selectedVariant ? (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
                gap: "0.75rem",
                padding: "0.75rem 1rem",
                margin: "0.75rem 0",
                borderRadius: "var(--radius, 8px)",
                background: "var(--surface-2, rgba(128, 128, 128, 0.08))",
                border: "1px solid var(--border, rgba(128, 128, 128, 0.2))",
              }}
            >
              <div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>Tồn kho hiện tại</div>
                <strong style={{ fontSize: "1.1rem" }}>{selectedVariant.stock_qty}</strong>
              </div>
              <div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>Đang giữ (Reserved)</div>
                <strong style={{ fontSize: "1.1rem" }}>{selectedVariant.held_qty}</strong>
              </div>
              <div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>Khả dụng</div>
                <strong style={{ fontSize: "1.1rem" }}>{selectedVariant.available_qty}</strong>
              </div>
              <div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>Dự kiến sau điều chỉnh</div>
                <strong
                  style={{
                    fontSize: "1.1rem",
                    color:
                      projectedStock !== undefined && projectedStock < 0
                        ? "var(--danger, #dc2626)"
                        : projectedStock !== undefined && projectedStock > selectedVariant.stock_qty
                          ? "var(--success, #16a34a)"
                          : projectedStock !== undefined && projectedStock < selectedVariant.stock_qty
                            ? "var(--warning, #d97706)"
                            : undefined,
                  }}
                >
                  {projectedStock}
                </strong>
              </div>
            </div>
          ) : null}

          <FormField label="Lý do * (bắt buộc)" error={errors.reason?.message}>
            <input
              {...register("reason")}
              placeholder="Kiểm kê định kỳ, hàng hỏng…"
            />
            <div style={{ display: "flex", gap: "0.35rem", marginTop: "0.4rem", flexWrap: "wrap", alignItems: "center" }}>
              <span className="muted" style={{ fontSize: "0.78rem" }}>Gợi ý:</span>
              {["Kiểm kê định kỳ", "Hàng hỏng / lỗi", "Thất lạc / thiếu hàng", "Bổ sung hàng dư"].map((reasonText) => (
                <Button
                  key={reasonText}
                  type="button"
                  variant="secondary"
                  style={{ padding: "0.2rem 0.55rem", fontSize: "0.8rem" }}
                  onClick={() => setValue("reason", reasonText, { shouldDirty: true, shouldValidate: true })}
                >
                  {reasonText}
                </Button>
              ))}
            </div>
          </FormField>
          <div style={{ marginTop: "1rem" }}>
            <Button type="submit" variant="primary" disabled={adjustStock.isPending}>
              <Check size={16} /> Ghi nhận điều chỉnh
            </Button>
          </div>
        </form>
      </Card>

      {error ? <Alert kind="error">{(error as Error).message}</Alert> : null}
      {isLoading ? <Spinner /> : null}
      <h3 style={{ marginBottom: ".5rem" }}>Lịch sử điều chỉnh</h3>
      {(adjustments?.items ?? []).length === 0 && !isLoading ? (
        <EmptyState text="Chưa có lịch sử điều chỉnh tồn kho." />
      ) : (
        <>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Biến thể</th>
                  <th>Δ Lượng</th>
                  <th>Trước → Sau</th>
                  <th>Lý do</th>
                  <th>Thời gian</th>
                </tr>
              </thead>
              <tbody>
                {(adjustments?.items ?? []).map((a) => (
                  <tr key={a.id}>
                    <td>{variantMap.get(a.variant_id)?.label ?? a.variant_id}</td>
                    <td
                      style={{
                        color: a.quantity_delta >= 0 ? "var(--ok)" : "var(--danger)",
                        fontWeight: 700,
                      }}
                    >
                      {a.quantity_delta >= 0 ? "+" : ""}
                      {a.quantity_delta}
                    </td>
                    <td>
                      {a.qty_before ?? "—"} → {a.qty_after ?? "—"}
                    </td>
                    <td className="muted">{a.reason}</td>
                    <td>{new Date(a.created_at).toLocaleString("vi-VN")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <AdminPagination
            page={page}
            pageSize={pageSize}
            total={adjustments?.total}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}
