import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Inbox, Check, Plus, ChevronRight, Trash2, Search, Pencil } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useStaffConfirmReceiptMutation,
  useStaffCreateReceiptMutation,
  useStaffDeleteReceiptMutation,
  useStaffProductsQuery,
  useStaffReceiptQuery,
  useStaffReceiptsQuery,
  useStaffReplaceReceiptMutation,
} from "../api/staff";
import { stockReceiptSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { receiptStatusLabel } from "../lib/formatters";
import { useToast } from "../lib/toast";
import { Card, Button, Alert, PageHeader, Chip, useConfirm } from "../components";
import { Spinner, EmptyState, usePathParam } from "./shared";
import { StaffLayout } from "./staff_layout";

type ReceiptFormValues = z.infer<typeof stockReceiptSchema>;

export function ReceiptsPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const { data, isLoading } = useStaffReceiptsQuery();
  const deleteReceipt = useStaffDeleteReceiptMutation();
  const confirmModal = useConfirm();

  async function removeDraft(id: string, code: string) {
    try {
      await deleteReceipt.mutateAsync(id);
      push("success", `Đã xóa phiếu nháp ${code}.`);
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
    <StaffLayout activePath="/staff/receipts">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title="Phiếu nhập kho"
          crumbs={[{ label: "Staff", to: "/staff" }, { label: "Phiếu nhập" }]}
          subtitle={`${data?.items?.length ?? 0} phiếu`}
          action={
            <Link to="/staff/receipts/new" className="btn btn-primary">
              <Plus size={14} /> Tạo phiếu nhập
            </Link>
          }
        />
        {isLoading ? <Spinner /> : null}
        {(data?.items ?? []).length === 0 && !isLoading ? (
          <EmptyState text="Chưa có phiếu nhập." icon={<Inbox size={24} />} />
        ) : null}

        {(data?.items ?? []).length > 0 ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Mã</th>
                  <th>Trạng thái</th>
                  <th>Số dòng</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {(data?.items ?? []).map((r) => (
                  <tr key={r.id}>
                    <td style={{ fontFamily: "monospace", fontWeight: 600 }}>{r.receipt_code}</td>
                    <td>
                      <span className={`badge-status ${r.status}`}>{receiptStatusLabel(r.status)}</span>
                    </td>
                    <td>{r.items?.length ?? 0}</td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      {r.status === "DRAFT" ? (
                        <Button
                          variant="ghost"
                          style={{ fontSize: "0.8rem", color: "var(--danger)", marginRight: "0.5rem" }}
                          disabled={deleteReceipt.isPending}
                          aria-label={`Xóa phiếu ${r.receipt_code}`}
                          onClick={() =>
                            confirmModal.request(
                              `Xóa phiếu nhập nháp ${r.receipt_code}?`,
                              () => void removeDraft(r.id, r.receipt_code),
                            )
                          }
                        >
                          <Trash2 size={14} /> Xóa
                        </Button>
                      ) : null}
                      <Link to={`/staff/receipts/${r.id}`} style={{ fontSize: "0.85rem" }}>
                        Xem <ChevronRight size={12} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
      {confirmModal.node}
    </StaffLayout>
  );
}

export function ReceiptDetailPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const id = usePathParam("id");
  const { data, isLoading } = useStaffReceiptQuery(id);
  const { data: products } = useStaffProductsQuery();
  const confirmReceipt = useStaffConfirmReceiptMutation(id);
  const deleteReceipt = useStaffDeleteReceiptMutation();
  const confirmModal = useConfirm();

  const variantInfo = new Map<string, { name: string; sku: string }>();
  (products?.items ?? []).forEach((p) =>
    p.variants.forEach((v) =>
      variantInfo.set(v.id, { name: `${p.name} ${v.variant_name}`, sku: v.sku }),
    ),
  );

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  return (
    <StaffLayout activePath="/staff/receipts">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title={data ? `Phiếu ${data.receipt_code}` : "Chi tiết phiếu"}
          crumbs={[
            { label: "Phiếu nhập", to: "/staff/receipts" },
            { label: data?.receipt_code ?? "" },
          ]}
        />
        {isLoading ? <Spinner /> : null}
        {data ? (
          <div>
            <div style={{ marginBottom: "1rem" }}>
              <span className={`badge-status ${data.status}`}>{receiptStatusLabel(data.status)}</span>
            </div>

            <table className="table">
              <thead>
                <tr>
                  <th>Sản phẩm</th>
                  <th>SKU</th>
                  <th>Số lượng</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((it, i) => {
                  const info = variantInfo.get(it.variant_id);
                  return (
                    <tr key={i}>
                      <td>{info?.name ?? it.variant_id}</td>
                      <td style={{ fontFamily: "monospace", fontSize: "0.8rem" }}>
                        {info?.sku ?? "—"}
                      </td>
                      <td>{it.quantity}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {data.status === "DRAFT" ? (
              <div style={{ marginTop: "1rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <Button
                  variant="primary"
                  disabled={confirmReceipt.isPending}
                  onClick={async () => {
                    try {
                      await confirmReceipt.mutateAsync();
                      push("success", "Đã xác nhận nhập kho.");
                    } catch (e) {
                      push("error", (e as Error).message);
                    }
                  }}
                >
                  Xác nhận nhập kho <Check size={16} />
                </Button>
                <Link to={`/staff/receipts/new?edit=${data.id}`} className="btn btn-secondary">
                  <Pencil size={15} /> Sửa phiếu nháp
                </Link>
                <Button
                  variant="danger"
                  disabled={deleteReceipt.isPending}
                  onClick={() =>
                    confirmModal.request(
                      `Xóa phiếu nhập nháp ${data.receipt_code}? Thao tác này không thể hoàn tác.`,
                      async () => {
                        try {
                          await deleteReceipt.mutateAsync(data.id);
                          push("success", `Đã xóa phiếu nháp ${data.receipt_code}.`);
                          navigate("/staff/receipts");
                        } catch (e) {
                          push("error", (e as Error).message);
                        }
                      },
                    )
                  }
                >
                  <Trash2 size={15} /> Xóa phiếu nháp
                </Button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
      {confirmModal.node}
    </StaffLayout>
  );
}

export function NewReceiptPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const editId = searchParams.get("edit") ?? "";
  const isEditing = !!editId;
  const [search, setSearch] = useState("");
  const { data: products } = useStaffProductsQuery();
  const { data: editingDraft } = useStaffReceiptQuery(editId);
  const createReceipt = useStaffCreateReceiptMutation();
  const replaceReceipt = useStaffReplaceReceiptMutation(editId);

  const {
    control,
    register,
    handleSubmit,
    getValues,
    setValue,
    reset,
    setError,
    formState: { errors },
  } = useForm<ReceiptFormValues>({
    resolver: zodResolver(stockReceiptSchema),
    defaultValues: { items: [{ variant_id: "", quantity: 1 }] },
  });

  const { fields, append, remove } = useFieldArray({
    control,
    name: "items",
  });

  useEffect(() => {
    if (isEditing && editingDraft?.items?.length) {
      reset({
        items: editingDraft.items.map((it) => ({
          variant_id: it.variant_id,
          quantity: it.quantity,
        })),
      });
    }
  }, [isEditing, editingDraft, reset]);

  const allVariants: { id: string; label: string }[] = (products?.items ?? []).flatMap((p) =>
    p.variants.map((v) => ({ id: v.id, label: `${p.name} ${v.variant_name} (${v.sku})` })),
  );

  const results = search.trim()
    ? allVariants.filter((v) => v.label.toLowerCase().includes(search.toLowerCase()))
    : [];

  function addVariantFromSearch(variantId: string) {
    const current = getValues("items");
    const existingIdx = current.findIndex((l) => l.variant_id === variantId);
    if (existingIdx >= 0) {
      setValue(`items.${existingIdx}.quantity`, (current[existingIdx].quantity || 0) + 1);
    } else {
      const emptyIdx = current.findIndex((l) => !l.variant_id);
      if (emptyIdx >= 0) {
        setValue(`items.${emptyIdx}`, { variant_id: variantId, quantity: 1 });
      } else {
        append({ variant_id: variantId, quantity: 1 });
      }
    }
    setSearch("");
  }

  async function onSubmit(values: ReceiptFormValues) {
    if (!token) return;
    try {
      const receipt = isEditing
        ? await replaceReceipt.mutateAsync(values.items)
        : await createReceipt.mutateAsync(values.items);
      push(
        "success",
        isEditing
          ? `Đã cập nhật phiếu nháp ${receipt.receipt_code}.`
          : `Đã tạo phiếu nháp ${receipt.receipt_code}.`,
      );
      navigate(`/staff/receipts/${receipt.id}`);
    } catch (e) {
      push("error", applyServerFieldErrors(e, setError));
    }
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  return (
    <StaffLayout activePath="/staff/receipts">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title={
            isEditing && editingDraft
              ? `Sửa phiếu nháp ${editingDraft.receipt_code}`
              : "Tạo phiếu nhập mới"
          }
          crumbs={[
            { label: "Phiếu nhập", to: "/staff/receipts" },
            { label: isEditing ? "Chỉnh sửa nháp" : "Tạo mới" },
          ]}
        />

        <Card style={{ marginBottom: "var(--sp-4)" }}>
          <div style={{ position: "relative", marginBottom: "0.5rem" }}>
            <input
              aria-label="Tìm sản phẩm nhập kho"
            placeholder="Tìm sản phẩm / SKU để thêm…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: "100%", padding: "0.5rem 0.8rem", paddingLeft: "2.2rem" }}
            />
            <Search
              size={16}
              style={{
                position: "absolute",
                left: 10,
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--muted)",
              }}
            />
          </div>
          {results.length > 0 ? (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginBottom: "0.75rem" }}>
              {results.slice(0, 10).map((v) => (
                <Chip key={v.id} tone="accent">
                  <button
                    type="button"
                    onClick={() => addVariantFromSearch(v.id)}
                    style={{ background: "none", border: "none", cursor: "pointer", color: "inherit" }}
                  >
                    {v.label}
                  </button>
                </Chip>
              ))}
            </div>
          ) : null}

          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", marginBottom: "1rem" }}>
              {fields.map((field, i) => (
                <div key={field.id}>
                  <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                    <select aria-label="Biến thể nhập kho" {...register(`items.${i}.variant_id`)} style={{ flex: 1 }}>
                      <option value="">— Chọn biến thể —</option>
                      {allVariants.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                    <input
                      aria-label="Số lượng nhập kho"
            type="number"
                      min={1}
                      {...register(`items.${i}.quantity`, { valueAsNumber: true })}
                      style={{ width: 70 }}
                    />
                    <button
                      type="button"
                      onClick={() =>
                        fields.length > 1
                          ? remove(i)
                          : setValue("items.0", { variant_id: "", quantity: 1 })
                      }
                      style={{ background: "none", border: "none", cursor: "pointer", color: "var(--danger)" }}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  {errors.items?.[i]?.variant_id?.message || errors.items?.[i]?.quantity?.message ? (
                    <div style={{ color: "var(--danger)", fontSize: "0.8rem", marginTop: "0.2rem" }}>
                      {errors.items[i]?.variant_id?.message || errors.items[i]?.quantity?.message}
                    </div>
                  ) : null}
                </div>
              ))}
              <Button
                type="button"
                variant="secondary"
                onClick={() => append({ variant_id: "", quantity: 1 })}
              >
                <Plus size={14} /> Thêm dòng
              </Button>
            </div>

            {errors.items?.message ? (
              <Alert kind="error">{errors.items.message}</Alert>
            ) : null}

            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <Button
                type="submit"
                variant="primary"
                disabled={createReceipt.isPending || replaceReceipt.isPending}
              >
                {isEditing ? "Lưu phiếu nháp" : "Tạo phiếu nháp"} <Check size={16} />
              </Button>
              <Link
                to={isEditing && editId ? `/staff/receipts/${editId}` : "/staff/receipts"}
                className="btn btn-secondary"
              >
                Hủy
              </Link>
            </div>
          </form>
        </Card>
      </div>
    </StaffLayout>
  );
}
