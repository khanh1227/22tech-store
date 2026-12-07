import { useState } from "react";
import { Plus, Trash2, Check } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminProductImageMutations,
  useAdminProductImagesQuery,
} from "../api/admin";
import { useToast } from "../lib/toast";
import { Button, Drawer, FormField } from "../components";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import type { Product, ProductImage } from "../lib/types";

export function ProductImagesDrawer({
  product,
  onClose,
}: {
  product: Product;
  onClose: () => void;
}) {
  const { token } = useAuth();
  const { push } = useToast();
  const { data: images = [] } = useAdminProductImagesQuery(product.id);
  const mutations = useAdminProductImageMutations(product.id);

  const [altDrafts, setAltDrafts] = useState<Record<string, string>>({});
  const [uploadAlt, setUploadAlt] = useState("");
  const [uploadVariantId, setUploadVariantId] = useState("");
  const isDirty = !!uploadAlt || images.some((image) =>
    altDrafts[image.id] !== undefined && altDrafts[image.id] !== (image.alt ?? ""));
  useAdminUnsavedChanges(isDirty);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !token) return;
    try {
      await mutations.upload.mutateAsync({
        file,
        alt: uploadAlt.trim() || undefined,
        variantId: uploadVariantId || null,
      });
      setUploadAlt("");
      push("success", "Đã tải ảnh lên.");
    } catch (err) {
      push("error", (err as Error).message);
    } finally {
      e.target.value = "";
    }
  }

  async function move(index: number, delta: -1 | 1) {
    if (!token) return;
    const target = index + delta;
    if (target < 0 || target >= images.length) return;
    const next = [...images];
    const [moved] = next.splice(index, 1);
    next.splice(target, 0, moved);
    try {
      await mutations.reorder.mutateAsync(next.map((i) => i.id));
      push("success", "Đã cập nhật thứ tự ảnh.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  async function saveAlt(image: ProductImage) {
    if (!token) return;
    try {
      await mutations.patch.mutateAsync({
        imageId: image.id,
        data: { alt: altDrafts[image.id] ?? image.alt ?? "" },
      });
      push("success", "Đã lưu alt.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  async function changeVariant(image: ProductImage, variantId: string) {
    if (!token) return;
    try {
      await mutations.patch.mutateAsync({
        imageId: image.id,
        data: { variant_id: variantId || null },
      });
      push("success", "Đã cập nhật biến thể cho ảnh.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  async function remove(imageId: string) {
    if (!token) return;
    try {
      await mutations.remove.mutateAsync(imageId);
      push("success", "Đã xóa ảnh.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  return (
    <Drawer open onClose={() => {
      if (!isDirty || window.confirm("Bỏ các mô tả ảnh chưa lưu?")) onClose();
    }} title={`Ảnh — ${product.name}`}>
      <div style={{ marginBottom: "1rem", display: "grid", gap: "0.5rem" }}>
        <FormField label="Alt text (tuỳ chọn)">
          <input
            value={uploadAlt}
            onChange={(e) => setUploadAlt(e.target.value)}
            placeholder="Mô tả ảnh sản phẩm…"
          />
        </FormField>
        {product.variants?.length ? (
          <FormField label="Gắn vào biến thể (tuỳ chọn)">
            <select value={uploadVariantId} onChange={(e) => setUploadVariantId(e.target.value)}>
              <option value="">Ảnh chung của sản phẩm</option>
              {product.variants.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.variant_name} ({v.sku})
                </option>
              ))}
            </select>
          </FormField>
        ) : null}
        <label style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            disabled={mutations.upload.isPending}
            onChange={handleFileUpload}
          />
          <Plus size={14} /> {mutations.upload.isPending ? "Đang tải…" : "Tải ảnh (JPEG/PNG/WEBP ≤ 5 MB)"}
        </label>
      </div>

      {images.length === 0 ? (
        <div className="muted">Chưa có ảnh trong kho lưu trữ.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          {images.map((img, idx) => (
            <div
              key={img.id}
              style={{
                display: "flex",
                gap: "0.75rem",
                alignItems: "center",
                borderBottom: "1px dashed var(--border)",
                paddingBottom: "0.6rem",
              }}
            >
              <img
                src={img.url_320}
                srcSet={`${img.url_320} 320w, ${img.url_800} 800w`}
                sizes="64px"
                alt={img.alt ?? product.name}
                width={64}
                height={64}
                loading="lazy"
                decoding="async"
                style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 6 }}
              />
              <div style={{ flex: 1, display: "grid", gap: "0.35rem" }}>
                <div style={{ fontSize: "0.75rem" }} className="muted">
                  #{idx + 1} · {img.width}×{img.height}
                </div>
                <div style={{ display: "flex", gap: "0.35rem" }}>
                  <input
                    value={altDrafts[img.id] ?? img.alt ?? ""}
                    onChange={(e) => {
                      const value = e.target.value;
                      setAltDrafts((drafts) => ({ ...drafts, [img.id]: value }));
                    }}
                    placeholder="Mô tả ảnh"
                    aria-label={`Mô tả ảnh ${idx + 1}`}
                    style={{ flex: 1 }}
                  />
                  <Button
                    variant="secondary"
                    aria-label={`Lưu mô tả ảnh ${idx + 1}`}
                    style={{ padding: "0.25rem 0.5rem", fontSize: "0.78rem" }}
                    onClick={() => void saveAlt(img)}
                  >
                    <Check size={14} />
                  </Button>
                </div>
                {product.variants?.length ? (
                  <select
                    aria-label={`Biến thể của ảnh ${idx + 1}`}
                    value={img.variant_id ?? ""}
                    onChange={(e) => void changeVariant(img, e.target.value)}
                    style={{ fontSize: "0.78rem" }}
                  >
                    <option value="">Ảnh chung</option>
                    {product.variants.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.variant_name} ({v.sku})
                      </option>
                    ))}
                  </select>
                ) : null}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                <Button
                  variant="ghost"
                  aria-label={`Đưa ảnh ${idx + 1} lên`}
                  style={{ padding: "0.2rem 0.45rem", fontSize: "0.75rem" }}
                  disabled={idx === 0}
                  onClick={() => void move(idx, -1)}
                >
                  ↑
                </Button>
                <Button
                  variant="ghost"
                  aria-label={`Đưa ảnh ${idx + 1} xuống`}
                  style={{ padding: "0.2rem 0.45rem", fontSize: "0.75rem" }}
                  disabled={idx === images.length - 1}
                  onClick={() => void move(idx, 1)}
                >
                  ↓
                </Button>
                <Button
                  variant="danger"
                  aria-label={`Xóa ảnh ${idx + 1}`}
                  style={{ padding: "0.2rem 0.45rem", fontSize: "0.75rem" }}
                  onClick={() => void remove(img.id)}
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </Drawer>
  );
}
