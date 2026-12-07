import { useEffect } from "react";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { RefreshCw } from "lucide-react";
import { adminProductSchema } from "../../lib/schemas";
import { applyServerFieldErrors } from "../../lib/formErrors";
import { useAdminUnsavedChanges } from "./AdminUnsavedChanges";
import { Alert, Button, Card, FormField, SectionHeader } from "../../components";
import { ApiClientError } from "../../lib/api";
import type { Category, Product } from "../../lib/types";

export type ProductFormValues = z.infer<typeof adminProductSchema>;

const EMPTY_DEFAULTS: ProductFormValues = {
  name: "",
  brand: "",
  description: "",
  image_url: "",
  category_id: "",
  status: "ACTIVE",
};

function toFormValues(product: Product | null): ProductFormValues {
  if (!product) return EMPTY_DEFAULTS;
  return {
    name: product.name,
    brand: product.brand ?? "",
    description: product.description ?? "",
    image_url: product.image_url ?? "",
    category_id: product.category_id,
    status: product.status === "INACTIVE" ? "INACTIVE" : "ACTIVE",
    version: product.version ?? 1,
  };
}

export function AdminProductForm({
  editingProduct,
  categories,
  conflictProductId,
  isSaving,
  onSave,
  onReloadConflict,
  onClose,
  onDirtyChange,
  onToast,
}: {
  editingProduct: Product | null;
  categories: Category[];
  conflictProductId: string | null;
  isSaving: boolean;
  onSave: (values: ProductFormValues) => Promise<void>;
  onReloadConflict: () => Promise<void>;
  onClose: () => void;
  onDirtyChange: (dirty: boolean) => void;
  onToast: (kind: "error" | "success" | "info", msg: string) => void;
}) {
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isDirty },
  } = useForm<ProductFormValues>({
    resolver: zodResolver(adminProductSchema),
    defaultValues: toFormValues(editingProduct),
  });

  useEffect(() => {
    reset(toFormValues(editingProduct));
  }, [editingProduct, reset]);

  useEffect(() => {
    onDirtyChange(isDirty);
    return () => onDirtyChange(false);
  }, [isDirty, onDirtyChange]);

  useAdminUnsavedChanges(isDirty);
  const previewUrl = useWatch({ control, name: "image_url" });
  const hasUploadedImages = (editingProduct?.images?.length ?? 0) > 0;

  async function submit(values: ProductFormValues) {
    try {
      await onSave(values);
    } catch (e) {
      if (
        editingProduct &&
        e instanceof ApiClientError &&
        e.status === 409 &&
        e.code === "VERSION_CONFLICT"
      ) {
        return;
      }
      onToast(
        "error",
        applyServerFieldErrors(e, setError, [
          "name",
          "brand",
          "description",
          "image_url",
          "category_id",
        ]),
      );
    }
  }

  return (
    <Card style={{ marginBottom: "var(--sp-4)" }}>
      <SectionHeader
        title={
          editingProduct
            ? `Chỉnh sửa: ${editingProduct.name} (v${editingProduct.version ?? 1})`
            : "Tạo sản phẩm mới"
        }
      />
      {conflictProductId ? (
        <Alert kind="warning">
          Dữ liệu sản phẩm đã bị thay đổi bởi phiên làm việc khác.{" "}
          <Button
            type="button"
            variant="secondary"
            style={{ marginLeft: "0.5rem", padding: "0.25rem 0.6rem", fontSize: "0.8rem" }}
            onClick={() => void onReloadConflict()}
          >
            <RefreshCw size={14} /> Tải lại bản mới nhất
          </Button>
        </Alert>
      ) : null}

      <form onSubmit={handleSubmit(submit)} className="product-form" noValidate>
        <div className="product-form-grid">
          <div className="stack">
            <FormField label="Tên sản phẩm *" error={errors.name?.message}>
              <input {...register("name")} />
            </FormField>
            <FormField label="Hãng" error={errors.brand?.message}>
              <input {...register("brand")} />
            </FormField>
            <FormField label="Danh mục *" error={errors.category_id?.message}>
              <select {...register("category_id")}>
                <option value="">— Chọn —</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Trạng thái" error={errors.status?.message}>
              <select {...register("status")}>
                <option value="ACTIVE">Đang bán</option>
                <option value="INACTIVE">Ngừng bán</option>
              </select>
            </FormField>
          </div>
          <div className="stack">
            <FormField label="Mô tả" error={errors.description?.message}>
              <textarea rows={3} {...register("description")} />
            </FormField>
            <FormField
              label="URL ảnh dự phòng (tuỳ chọn)"
              hint={
                hasUploadedImages
                  ? "Sản phẩm đã có ảnh tải lên trong mục Ảnh — storefront ưu tiên dùng ảnh tải lên trước URL này."
                  : "Ví dụ: /images/products/my-product.png (hoặc tải ảnh trực tiếp ở nút Ảnh sau khi tạo)"
              }
              error={errors.image_url?.message}
            >
              <input {...register("image_url")} />
            </FormField>
            <div style={{ display: "flex", gap: ".5rem", alignItems: "center" }}>
              {previewUrl ? (
                <img src={previewUrl} alt="preview" className="form-image-preview" />
              ) : (
                <div className="form-image-placeholder">Ảnh</div>
              )}
              <span className="muted" style={{ fontSize: ".75rem" }}>Xem trước ảnh</span>
            </div>
          </div>
        </div>
        <div style={{ marginTop: "var(--sp-4)", display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              if (isDirty && !window.confirm("Bỏ các thay đổi chưa lưu của sản phẩm?")) return;
              onClose();
            }}
          >
            Hủy
          </Button>
          <Button type="submit" variant="primary" disabled={isSaving}>
            {editingProduct ? "Lưu thay đổi" : "Tạo sản phẩm"}
          </Button>
        </div>
      </form>
    </Card>
  );
}
