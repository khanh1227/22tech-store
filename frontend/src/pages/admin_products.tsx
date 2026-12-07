import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, X, Pencil, Trash2 } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminCategoryOptionsQuery,
  useAdminCreateProductMutation,
  useAdminDeleteProductMutation,
  useAdminPatchProductMutation,
  useAdminProductsQuery,
} from "../api/admin";
import { api, ApiClientError } from "../lib/api";
import { AdminListFilters, AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { AdminProductForm, type ProductFormValues } from "../components/admin/AdminProductForm";
import { useToast } from "../lib/toast";
import {
  Button,
  Alert,
  FormField,
  PageHeader,
  useConfirm,
} from "../components";
import { ProductImg } from "../components/common/ProductImg";
import { EmptyState, Spinner } from "./shared";
import { VariantDrawer } from "./admin_product_variant";
import { ProductImagesDrawer } from "./admin_product_images";
import type { Product } from "../lib/types";

export function AdminProductsPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const { params, page, setFilters, setPage } = useAdminListFilters();
  const status = params.status === "ACTIVE" || params.status === "INACTIVE" ? params.status : undefined;
  const pageSize = 20;
  const { data, isLoading, error, refetch } = useAdminProductsQuery({
    page, page_size: pageSize, search: params.search, category_id: params.category_id, status,
  });
  const { data: categories, error: categoryError, isLoading: categoriesLoading } = useAdminCategoryOptionsQuery();
  const categoryNames = new Map(categories?.map((category) => [category.id, category.name]));
  const createProduct = useAdminCreateProductMutation();
  const patchProduct = useAdminPatchProductMutation();
  const deleteProduct = useAdminDeleteProductMutation();
  const confirmModal = useConfirm();

  const [showForm, setShowForm] = useState(false);
  const [formDirty, setFormDirty] = useState(false);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [conflictProductId, setConflictProductId] = useState<string | null>(null);
  const [drawerProduct, setDrawerProduct] = useState<Product | null>(null);
  const [imageDrawerProduct, setImageDrawerProduct] = useState<Product | null>(null);

  function canDiscardForm() {
    return !showForm || !formDirty || window.confirm("Bỏ các thay đổi chưa lưu của sản phẩm?");
  }

  function openCreate() {
    setEditingProduct(null);
    setConflictProductId(null);
    setShowForm(true);
  }

  function openEdit(p: Product) {
    setEditingProduct(p);
    setConflictProductId(null);
    setShowForm(true);
  }

  async function reloadLatestForConflict() {
    if (!token || !conflictProductId || !canDiscardForm()) return;
    try {
      openEdit(await api.adminProduct(token, conflictProductId));
      push("info", "Đã tải lại dữ liệu mới nhất.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  async function handleSave(values: ProductFormValues) {
    if (!token) return;
    setConflictProductId(null);
    try {
      if (editingProduct) {
        await patchProduct.mutateAsync({
          id: editingProduct.id,
          data: {
            name: values.name,
            brand: values.brand || null,
            description: values.description || null,
            image_url: values.image_url || null,
            category_id: values.category_id,
            status: values.status,
            version: values.version ?? editingProduct.version ?? 1,
          },
        });
        push("success", "Đã cập nhật sản phẩm.");
      } else {
        await createProduct.mutateAsync({
          name: values.name,
          brand: values.brand || null,
          description: values.description || null,
          image_url: values.image_url || null,
          category_id: values.category_id,
          status: values.status,
        });
        push("success", "Đã tạo sản phẩm.");
      }
      setShowForm(false);
      setEditingProduct(null);
    } catch (e) {
      if (
        editingProduct &&
        e instanceof ApiClientError &&
        e.status === 409 &&
        e.code === "VERSION_CONFLICT"
      ) {
        setConflictProductId(editingProduct.id);
        push("error", "Dữ liệu đã được người khác cập nhật (VERSION_CONFLICT).");
      }
      throw e;
    }
  }

  async function toggleStatus(p: Product) {
    if (!token) return;
    try {
      await patchProduct.mutateAsync({
        id: p.id,
        data: {
          status: p.status === "ACTIVE" ? "INACTIVE" : "ACTIVE",
          version: p.version ?? 1,
        },
      });
      push("success", p.status === "ACTIVE" ? "Đã ngừng bán." : "Đã đưa ra bán.");
    } catch (e) {
      if (e instanceof ApiClientError && e.status === 409 && e.code === "VERSION_CONFLICT") {
        push("error", "Phiên bản sản phẩm đã thay đổi. Đang tải lại danh sách…");
        void refetch();
        return;
      }
      push("error", (e as Error).message);
    }
  }

  async function removeProduct(p: Product) {
    if (!token) return;
    try {
      await deleteProduct.mutateAsync({ id: p.id, version: p.version ?? 1 });
      if (editingProduct?.id === p.id) {
        setShowForm(false);
        setEditingProduct(null);
      }
      if (drawerProduct?.id === p.id) setDrawerProduct(null);
      if (imageDrawerProduct?.id === p.id) setImageDrawerProduct(null);
      push("success", `Đã xóa sản phẩm “${p.name}”.`);
    } catch (e) {
      if (e instanceof ApiClientError && e.status === 409 && e.code === "VERSION_CONFLICT") {
        push("error", "Phiên bản sản phẩm đã thay đổi. Đang tải lại danh sách…");
        void refetch();
        return;
      }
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
        title="Sản phẩm"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Sản phẩm" }]}
        subtitle={data ? `${data.total} sản phẩm` : undefined}
        action={
          <Button
            variant="primary"
            onClick={() => {
              if (showForm) {
                if (canDiscardForm()) {
                  setShowForm(false);
                  setEditingProduct(null);
                }
              } else openCreate();
            }}
          >
            {showForm ? <><X size={14} /> Đóng</> : <><Plus size={14} /> Tạo mới</>}
          </Button>
        }
      />

      {showForm ? (
        <AdminProductForm
          editingProduct={editingProduct}
          categories={categories ?? []}
          conflictProductId={conflictProductId}
          isSaving={createProduct.isPending || patchProduct.isPending}
          onSave={handleSave}
          onReloadConflict={reloadLatestForConflict}
          onClose={() => {
            setShowForm(false);
            setEditingProduct(null);
          }}
          onDirtyChange={setFormDirty}
          onToast={push}
        />
      ) : null}

      <AdminListFilters search={params.search ?? ""} placeholder="Tên sản phẩm, hãng hoặc SKU"
        onSearch={(search) => setFilters({ search })}
        onClear={() => setFilters({ search: undefined, category_id: undefined, status: undefined })}>
        <FormField label="Danh mục">
          <select value={params.category_id ?? ""} disabled={categoriesLoading || !!categoryError}
            onChange={(event) => setFilters({ category_id: event.target.value })}>
            <option value="">Tất cả danh mục</option>
            {categories?.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
          </select>
        </FormField>
        <FormField label="Trạng thái">
          <select value={status ?? ""} onChange={(event) => setFilters({ status: event.target.value })}>
            <option value="">Tất cả trạng thái</option>
            <option value="ACTIVE">Đang bán</option>
            <option value="INACTIVE">Ngừng bán</option>
          </select>
        </FormField>
      </AdminListFilters>
      {categoryError && <Alert kind="error">Không tải được danh mục. {categoryError.message}</Alert>}
      {error && <Alert kind="error">{error.message}</Alert>}
      {isLoading ? <Spinner /> : null}
      {data?.items.length === 0 && <EmptyState text="Không tìm thấy sản phẩm trên trang này." />}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Sản phẩm</th>
              <th>Hãng</th>
              <th>Danh mục</th>
              <th>Biến thể</th>
              <th>Trạng thái</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(data?.items ?? []).map((p) => (
              <tr key={p.id}>
                <td>
                  <div style={{ display: "flex", alignItems: "center", gap: ".5rem" }}>
                    {p.images?.length || p.image_url ? (
                      <ProductImg
                        images={p.images}
                        fallbackUrl={p.image_url}
                        alt=""
                        width={32}
                        height={32}
                        sizes="32px"
                        style={{ width: 32, height: 32, objectFit: "cover", borderRadius: 4 }}
                      />
                    ) : null}
                    <strong>{p.name}</strong>
                  </div>
                </td>
                <td>{p.brand || "—"}</td>
                <td>{categoryNames.get(p.category_id) ?? "—"}</td>
                <td className="muted">{p.variants?.length ?? 0}</td>
                <td><span className={`badge-status ${p.status}`}>{p.status === "ACTIVE" ? "Đang bán" : "Ngừng bán"}</span></td>
                <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                  <Button
                    variant="ghost"
                    style={{ fontSize: ".8rem", padding: ".3rem .6rem", marginRight: ".4rem" }}
                    onClick={() => { if (canDiscardForm()) openEdit(p); }}
                  >
                    <Pencil size={14} /> Sửa
                  </Button>
                  <Button
                    variant="ghost"
                    style={{ fontSize: ".8rem", padding: ".3rem .6rem", marginRight: ".4rem" }}
                    onClick={() => setImageDrawerProduct(p)}
                  >
                    Ảnh ({p.images?.length ?? 0})
                  </Button>
                  <Button
                    variant="ghost"
                    style={{ fontSize: ".8rem", padding: ".3rem .6rem", marginRight: ".4rem" }}
                    onClick={() => setDrawerProduct(p)}
                  >
                    <Pencil size={14} /> Biến thể
                  </Button>
                  <Button
                    variant={p.status === "ACTIVE" ? "secondary" : "primary"}
                    style={{ fontSize: ".8rem", padding: ".3rem .6rem", marginRight: ".4rem" }}
                    onClick={() => void toggleStatus(p)}
                  >
                    {p.status === "ACTIVE" ? "Ngừng bán" : "Đưa ra bán"}
                  </Button>
                  <Button
                    variant="ghost"
                    style={{ fontSize: ".8rem", padding: ".3rem .5rem", color: "var(--danger)" }}
                    disabled={deleteProduct.isPending}
                    aria-label={`Xóa ${p.name}`}
                    onClick={() =>
                      confirmModal.request(
                        `Xóa vĩnh viễn sản phẩm “${p.name}”? (Chỉ xóa được khi sản phẩm chưa có đơn hàng, phiếu nhập hoặc biến động kho.)`,
                        () => void removeProduct(p),
                      )
                    }
                  >
                    <Trash2 size={14} /> Xóa
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <AdminPagination page={page} pageSize={pageSize} total={data?.total} onPageChange={setPage} />

      <VariantDrawer
        product={drawerProduct}
        onClose={() => setDrawerProduct(null)}
        onProductUpdated={(updated) => setDrawerProduct(updated)}
      />
      {imageDrawerProduct && (
        <ProductImagesDrawer
          key={imageDrawerProduct.id}
          product={imageDrawerProduct}
          onClose={() => setImageDrawerProduct(null)}
        />
      )}
      {confirmModal.node}
    </div>
  );
}
