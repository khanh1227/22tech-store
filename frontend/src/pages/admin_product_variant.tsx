import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Check, Plus, Package, SlidersHorizontal, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminCreateVariantMutation,
  useAdminDeleteVariantMutation,
  useAdminPatchVariantMutation,
  useAdminSpecDefinitionsQuery,
  useAdminUpsertVariantSpecsMutation,
} from "../api/admin";
import { api, ApiClientError } from "../lib/api";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import { adminVariantSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { useToast } from "../lib/toast";
import { Button, Alert, Chip, FormField, Drawer, useConfirm } from "../components";
import { formatVnd, itemStatusLabel } from "../lib/formatters";
import { EmptyState } from "./shared";
import type { Product, ProductVariant } from "../lib/types";

type VariantFormValues = z.infer<typeof adminVariantSchema>;

export function VariantDrawer({
  product,
  onClose,
  onProductUpdated,
}: {
  product: Product | null;
  onClose: () => void;
  onProductUpdated: (p: Product) => void;
}) {
  const { token } = useAuth();
  const { push } = useToast();
  const { data: specDefs = [] } = useAdminSpecDefinitionsQuery(product?.category_id);
  const createVariant = useAdminCreateVariantMutation();
  const patchVariant = useAdminPatchVariantMutation();
  const deleteVariant = useAdminDeleteVariantMutation();
  const upsertSpecs = useAdminUpsertVariantSpecsMutation();
  const confirmModal = useConfirm();

  const [editingVariant, setEditingVariant] = useState<ProductVariant | null>(null);
  const [conflictVariantId, setConflictVariantId] = useState<string | null>(null);
  const [specValues, setSpecValues] = useState<Record<string, string>>({});
  const [activeVariant, setActiveVariant] = useState<ProductVariant | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isDirty },
  } = useForm<VariantFormValues>({
    resolver: zodResolver(adminVariantSchema),
    defaultValues: {
      sku: "",
      barcode: "",
      variant_name: "",
      price_vnd: 0,
      low_stock_threshold: null,
      status: "ACTIVE",
    },
  });
  const specsDirty = activeVariant && Object.entries(specValues).some(([id, value]) =>
    value !== (activeVariant.specs?.find((spec) => spec.definition_id === id)?.value_text ?? ""));
  const hasDraft = !!product && (isDirty || !!specsDirty);
  useAdminUnsavedChanges(hasDraft);

  function startCreateMode() {
    setEditingVariant(null);
    setConflictVariantId(null);
    reset({
      sku: "",
      barcode: "",
      variant_name: "",
      price_vnd: 0,
      low_stock_threshold: null,
      status: "ACTIVE",
    });
  }

  function startEditMode(v: ProductVariant) {
    setEditingVariant(v);
    setConflictVariantId(null);
    reset({
      sku: v.sku,
      barcode: v.barcode ?? "",
      variant_name: v.variant_name,
      price_vnd: v.price_vnd,
      low_stock_threshold: v.low_stock_threshold ?? null,
      status: v.status === "INACTIVE" ? "INACTIVE" : "ACTIVE",
      version: v.version ?? 1,
    });
  }

  async function refreshDrawerProduct() {
    if (!token || !product) return null;
    try {
      const updated = await api.adminProduct(token, product.id);
      onProductUpdated(updated);
      return updated;
    } catch (error) {
      push("error", (error as Error).message);
      return null;
    }
  }

  async function reloadLatestVariant() {
    const updatedProduct = await refreshDrawerProduct();
    const latest = updatedProduct?.variants.find((v) => v.id === conflictVariantId);
    if (latest) {
      startEditMode(latest);
      push("info", "Đã tải lại thông tin biến thể mới nhất.");
    }
    setConflictVariantId(null);
  }

  async function onSubmitVariant(values: VariantFormValues) {
    if (!token || !product) return;
    setConflictVariantId(null);
    try {
      if (editingVariant) {
        await patchVariant.mutateAsync({
          id: editingVariant.id,
          data: {
            sku: values.sku,
            barcode: values.barcode ? values.barcode : null,
            variant_name: values.variant_name,
            price_vnd: values.price_vnd,
            low_stock_threshold: values.low_stock_threshold ?? null,
            status: values.status,
            version: values.version ?? editingVariant.version ?? 1,
          },
        });
        push("success", "Đã cập nhật biến thể.");
        startCreateMode();
      } else {
        await createVariant.mutateAsync({
          productId: product.id,
          data: {
            sku: values.sku,
            barcode: values.barcode ? values.barcode : null,
            variant_name: values.variant_name,
            price_vnd: values.price_vnd,
            low_stock_threshold: values.low_stock_threshold ?? null,
            status: values.status,
          },
        });
        push("success", "Đã tạo biến thể mới.");
        startCreateMode();
      }
      await refreshDrawerProduct();
    } catch (e) {
      if (
        editingVariant &&
        e instanceof ApiClientError &&
        e.status === 409 &&
        e.code === "VERSION_CONFLICT"
      ) {
        setConflictVariantId(editingVariant.id);
        push("error", "Biến thể đã được chỉnh sửa bởi người khác (VERSION_CONFLICT).");
        return;
      }
      push(
        "error",
        applyServerFieldErrors(e, setError, [
          "sku",
          "barcode",
          "variant_name",
          "price_vnd",
          "low_stock_threshold",
        ]),
      );
    }
  }

  async function saveSpecs() {
    if (!token || !activeVariant) return;
    const specs = Object.entries(specValues).map(([definition_id, value_text]) => ({
      definition_id,
      value_text,
    }));
    try {
      await upsertSpecs.mutateAsync({ variantId: activeVariant.id, specs });
      push("success", "Đã lưu thông số kỹ thuật.");
      setActiveVariant(null);
      setSpecValues({});
      await refreshDrawerProduct();
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  function selectVariantForSpecs(v: ProductVariant) {
    setActiveVariant(v);
    const seed: Record<string, string> = {};
    (v.specs ?? []).forEach((s) => {
      seed[s.definition_id] = s.value_text;
    });
    setSpecValues(seed);
  }

  async function removeVariant(v: ProductVariant) {
    if (!token || !product) return;
    try {
      await deleteVariant.mutateAsync({ id: v.id, version: v.version ?? 1 });
      if (editingVariant?.id === v.id) startCreateMode();
      if (activeVariant?.id === v.id) {
        setActiveVariant(null);
        setSpecValues({});
      }
      await refreshDrawerProduct();
      push("success", `Đã xóa biến thể ${v.sku}.`);
    } catch (e) {
      if (e instanceof ApiClientError && e.status === 409 && e.code === "VERSION_CONFLICT") {
        await refreshDrawerProduct();
        push("error", "Biến thể đã được cập nhật từ phiên khác. Đã tải lại danh sách.");
        return;
      }
      push("error", (e as Error).message);
    }
  }

  if (!product) return null;

  return (
    <Drawer open onClose={() => {
      if (!hasDraft || window.confirm("Bỏ các thay đổi chưa lưu của biến thể?")) {
        startCreateMode();
        setActiveVariant(null);
        setSpecValues({});
        onClose();
      }
    }} title={`Biến thể — ${product.name}`}>
      <h4 style={{ marginBottom: ".5rem" }}>
        Biến thể hiện có ({product.variants?.length ?? 0})
      </h4>
      {product.variants?.length ? (
        product.variants.map((v) => (
          <div key={v.id} style={{ padding: ".4rem 0", borderBottom: "1px dashed var(--border)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <strong>{v.variant_name}</strong>{" "}
                <span className="muted" style={{ fontSize: ".8rem" }}>{v.sku}</span>
              </div>
              <div style={{ display: "flex", gap: ".4rem", alignItems: "center", flexShrink: 0, whiteSpace: "nowrap" }}>
                <span style={{ fontSize: ".85rem", fontWeight: 600 }}>{formatVnd(v.price_vnd)}</span>
                <Chip tone={v.status === "ACTIVE" ? "ok" : "neutral"}>
                  {itemStatusLabel(v.status, "product")}
                </Chip>
                <button
                  type="button"
                  title="Sửa biến thể"
                  onClick={() => startEditMode(v)}
                  style={{ background: "none", border: "none", cursor: "pointer", color: "var(--muted)" }}
                >
                  <Pencil size={14} />
                </button>
                <button
                  type="button"
                  title="Thông số kỹ thuật"
                  onClick={() => selectVariantForSpecs(v)}
                  style={{ background: "none", border: "none", cursor: "pointer", color: "var(--accent)" }}
                >
                  <SlidersHorizontal size={14} />
                </button>
                <button
                  type="button"
                  title={`Xóa biến thể ${v.sku}`}
                  aria-label={`Xóa biến thể ${v.sku}`}
                  disabled={deleteVariant.isPending}
                  onClick={() =>
                    confirmModal.request(
                      `Xóa vĩnh viễn biến thể ${v.sku} (${v.variant_name})? (Chỉ xóa được khi chưa có đơn hàng, phiếu nhập hoặc biến động kho.)`,
                      () => void removeVariant(v),
                    )
                  }
                  style={{ background: "none", border: "none", cursor: "pointer", color: "var(--danger)" }}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
            {v.specs?.length ? (
              <div style={{ marginTop: ".3rem", fontSize: ".8rem" }}>
                {v.specs.map((s) => (
                  <span key={s.definition_id} style={{ display: "inline-block", marginRight: ".75rem", color: "var(--muted)" }}>
                    {s.name} <strong style={{ color: "var(--text)" }}>{s.value_text}</strong>
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        ))
      ) : (
        <EmptyState text="Chưa có biến thể nào. Tạo bên dưới." icon={<Package size={24} />} />
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", margin: "1.25rem 0 .5rem" }}>
        <h4 style={{ margin: 0 }}>
          {editingVariant
            ? `Sửa biến thể: ${editingVariant.sku} (v${editingVariant.version ?? 1})`
            : "Tạo biến thể mới"}
        </h4>
        {editingVariant ? (
          <Button type="button" variant="ghost" onClick={startCreateMode} style={{ fontSize: ".8rem" }}>
            Hủy sửa
          </Button>
        ) : null}
      </div>

      {conflictVariantId ? (
        <Alert kind="warning">
          Biến thể đã bị thay đổi bởi phiên khác.{" "}
          <Button
            type="button"
            variant="secondary"
            style={{ marginLeft: "0.5rem", padding: "0.2rem 0.5rem", fontSize: "0.78rem" }}
            onClick={() => void reloadLatestVariant()}
          >
            <RefreshCw size={13} /> Tải lại bản mới nhất
          </Button>
        </Alert>
      ) : null}

      <form onSubmit={handleSubmit(onSubmitVariant)} noValidate>
        <div className="form-grid-2">
          <FormField label="SKU *" error={errors.sku?.message}>
            <input {...register("sku")} placeholder="LK-16G-512G-GRAY" />
          </FormField>
          <FormField label="Tên cấu hình *" error={errors.variant_name?.message}>
            <input {...register("variant_name")} placeholder="16GB/512GB Xám" />
          </FormField>
          <FormField label="Giá bán (VND) *" error={errors.price_vnd?.message}>
            <input type="number" min={0} {...register("price_vnd", { valueAsNumber: true })} />
          </FormField>
          <FormField label="Trạng thái" error={errors.status?.message}>
            <select {...register("status")}>
              <option value="ACTIVE">Đang bán</option>
              <option value="INACTIVE">Ngừng bán</option>
            </select>
          </FormField>
          <FormField label="Barcode" error={errors.barcode?.message}>
            <input {...register("barcode")} placeholder="893..." />
          </FormField>
          <FormField label="Ngưỡng tồn thấp" error={errors.low_stock_threshold?.message}>
            <input
              type="number"
              min={0}
              {...register("low_stock_threshold", {
                setValueAs: (v) => (v === "" || v === null || v === undefined ? null : Number(v)),
              })}
            />
          </FormField>
        </div>
        <div style={{ marginTop: ".75rem" }}>
          <Button
            type="submit"
            variant="primary"
            disabled={createVariant.isPending || patchVariant.isPending}
          >
            {editingVariant ? (
              <><Check size={14} /> Lưu biến thể</>
            ) : (
              <><Plus size={14} /> Tạo biến thể</>
            )}
          </Button>
        </div>
      </form>

      {activeVariant ? (
        <div style={{ marginTop: "1.5rem" }}>
          <h4 style={{ marginBottom: ".5rem" }}>
            Thông số kỹ thuật — {activeVariant.variant_name} ({activeVariant.sku})
          </h4>
          {specDefs.length === 0 ? (
            <Alert kind="info">
              Danh mục này chưa có thuộc tính mẫu. Tạo thuộc tính trong trang{" "}
              <Link to="/admin/categories" style={{ fontWeight: 600 }}>Danh mục</Link> trước.
            </Alert>
          ) : (
            specDefs.map((d) => (
              <div key={d.id} style={{ marginBottom: ".6rem" }}>
                <label style={{ fontSize: ".85rem", fontWeight: 600, display: "block", marginBottom: ".25rem" }}>
                  {d.name}
                  {d.unit ? ` (${d.unit})` : ""}
                  {d.is_filterable ? <Chip tone="accent"> Lọc được</Chip> : null}
                </label>
                <input
                  value={specValues[d.id] ?? ""}
                  onChange={(e) => setSpecValues({ ...specValues, [d.id]: e.target.value })}
                  placeholder="Nhập giá trị…"
                />
              </div>
            ))
          )}
          <div style={{ display: "flex", gap: ".5rem", marginTop: ".75rem" }}>
            <Button
              variant="primary"
              onClick={() => void saveSpecs()}
              disabled={specDefs.length === 0 || upsertSpecs.isPending}
            >
              <Check size={14} /> Lưu thông số
            </Button>
            <Button variant="ghost" onClick={() => setActiveVariant(null)}>Hủy</Button>
          </div>
        </div>
      ) : null}
      {confirmModal.node}
    </Drawer>
  );
}
