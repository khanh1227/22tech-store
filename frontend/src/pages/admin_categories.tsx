import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AdminListFilters, AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import { Link } from "react-router-dom";
import { Check, Folder, Pencil, Plus, Trash2 } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminCategoriesQuery,
  useAdminCreateCategoryMutation,
  useAdminCreateSpecDefinitionMutation,
  useAdminDeleteCategoryMutation,
  useAdminDeleteSpecDefinitionMutation,
  useAdminPatchCategoryMutation,
  useAdminPatchSpecDefinitionMutation,
  useAdminSpecDefinitionsQuery,
} from "../api/admin";
import { adminCategorySchema, adminSpecDefinitionSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { useToast } from "../lib/toast";
import { itemStatusLabel } from "../lib/formatters";
import {
  Card,
  Button,
  Alert,
  Chip,
  SectionHeader,
  PageHeader,
  FormField,
  useConfirm,
} from "../components";
import { Spinner, EmptyState } from "./shared";
import type { Category, SpecDefinition } from "../lib/types";

type CategoryFormValues = z.infer<typeof adminCategorySchema>;
type SpecFormValues = z.infer<typeof adminSpecDefinitionSchema>;

const emptyCategory: CategoryFormValues = { name: "", description: "", status: "ACTIVE" };
const emptySpec: SpecFormValues = { code: "", name: "", unit: "", is_filterable: false };

export function AdminCategoriesPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const { params, page, setFilters, setPage } = useAdminListFilters();
  const status = params.status === "ACTIVE" || params.status === "INACTIVE" ? params.status : undefined;
  const pageSize = 20;
  const { data, isLoading, error } = useAdminCategoriesQuery({ page, page_size: pageSize, search: params.search, status });
  const createCategory = useAdminCreateCategoryMutation();
  const patchCategory = useAdminPatchCategoryMutation();
  const deleteCategory = useAdminDeleteCategoryMutation();
  const confirmModal = useConfirm();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [activeCat, setActiveCat] = useState<Category | null>(null);
  const [editingSpec, setEditingSpec] = useState<SpecDefinition | null>(null);

  const { data: specs = [] } = useAdminSpecDefinitionsQuery(activeCat?.id);
  const createSpec = useAdminCreateSpecDefinitionMutation(activeCat?.id ?? "");
  const patchSpec = useAdminPatchSpecDefinitionMutation(activeCat?.id ?? "");
  const deleteSpec = useAdminDeleteSpecDefinitionMutation(activeCat?.id ?? "");

  const catForm = useForm<CategoryFormValues>({
    resolver: zodResolver(adminCategorySchema),
    defaultValues: emptyCategory,
  });
  const specForm = useForm<SpecFormValues>({
    resolver: zodResolver(adminSpecDefinitionSchema),
    defaultValues: emptySpec,
  });

  useAdminUnsavedChanges(catForm.formState.isDirty || specForm.formState.isDirty);

  async function submitCategory(values: CategoryFormValues) {
    if (!token) return;
    try {
      if (editingId) {
        await patchCategory.mutateAsync({
          id: editingId,
          data: {
            name: values.name,
            description: values.description || undefined,
            status: values.status,
          },
        });
        push("success", "Đã cập nhật danh mục.");
      } else {
        await createCategory.mutateAsync({
          name: values.name,
          description: values.description || undefined,
          status: values.status,
        });
        push("success", "Đã tạo danh mục.");
      }
      catForm.reset(emptyCategory);
      setEditingId(null);
    } catch (e2) {
      push("error", applyServerFieldErrors(e2, catForm.setError, ["name", "description", "status"]));
    }
  }

  async function submitSpec(values: SpecFormValues) {
    if (!token || !activeCat) return;
    try {
      if (editingSpec) {
        await patchSpec.mutateAsync({
          id: editingSpec.id,
          data: {
            code: values.code,
            name: values.name,
            unit: values.unit || null,
            is_filterable: values.is_filterable,
          },
        });
        push("success", "Đã cập nhật thuộc tính.");
        setEditingSpec(null);
      } else {
        await createSpec.mutateAsync({
          code: values.code,
          name: values.name,
          unit: values.unit || undefined,
          is_filterable: values.is_filterable,
        });
        push("success", "Đã thêm thuộc tính.");
      }
      specForm.reset(emptySpec);
    } catch (e) {
      push("error", applyServerFieldErrors(e, specForm.setError, ["code", "name", "unit"]));
    }
  }

  async function removeCategory(c: Category) {
    if (!token) return;
    try {
      await deleteCategory.mutateAsync(c.id);
      if (editingId === c.id) {
        setEditingId(null);
        catForm.reset(emptyCategory);
      }
      if (activeCat?.id === c.id) {
        setActiveCat(null);
        setEditingSpec(null);
        specForm.reset(emptySpec);
      }
      push("success", `Đã xóa danh mục “${c.name}”.`);
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  async function removeSpec(specId: string, specName: string) {
    if (!token || !activeCat) return;
    try {
      await deleteSpec.mutateAsync(specId);
      if (editingSpec?.id === specId) {
        setEditingSpec(null);
        specForm.reset(emptySpec);
      }
      push("success", `Đã xóa thuộc tính “${specName}”.`);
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
        title="Danh mục"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Danh mục" }]}
        subtitle={data ? `${data.total} danh mục` : undefined}
      />

      <AdminListFilters search={params.search ?? ""} placeholder="Tên danh mục"
        onSearch={(search) => setFilters({ search })}
        onClear={() => setFilters({ search: undefined, status: undefined })}>
        <FormField label="Trạng thái">
          <select value={status ?? ""} onChange={(event) => setFilters({ status: event.target.value })}>
            <option value="">Tất cả trạng thái</option>
            <option value="ACTIVE">Đang hiển thị</option>
            <option value="INACTIVE">Đã ẩn</option>
          </select>
        </FormField>
      </AdminListFilters>
      {error && <Alert kind="error">{error.message}</Alert>}

      <div className="grid-2">
        <div>
          <Card style={{ marginBottom: "var(--sp-4)" }}>
            <SectionHeader
              title={editingId ? "Sửa danh mục" : "Tạo danh mục mới"}
              action={
                editingId ? (
                  <Button
                    variant="ghost"
                    onClick={() => {
                      if (catForm.formState.isDirty && !window.confirm("Bỏ các thay đổi chưa lưu của danh mục?")) return;
                      setEditingId(null);
                      catForm.reset(emptyCategory);
                    }}
                  >
                    Hủy
                  </Button>
                ) : null
              }
            />
            <form onSubmit={catForm.handleSubmit(submitCategory)} className="stack" noValidate>
              <FormField label="Tên *" error={catForm.formState.errors.name?.message}>
                <input {...catForm.register("name")} />
              </FormField>
              <FormField label="Mô tả" error={catForm.formState.errors.description?.message}>
                <textarea rows={2} {...catForm.register("description")} />
              </FormField>
              <FormField label="Trạng thái" error={catForm.formState.errors.status?.message}>
                <select {...catForm.register("status")}>
                  <option value="ACTIVE">Đang hiển thị</option>
                  <option value="INACTIVE">Đã ẩn</option>
                </select>
              </FormField>
              <Button variant="primary" type="submit" disabled={createCategory.isPending || patchCategory.isPending}>
                {editingId ? "Cập nhật" : "Tạo danh mục"}
              </Button>
            </form>
          </Card>

          {isLoading ? <Spinner /> : null}
          {data?.items.length === 0 && <p className="muted">Không tìm thấy danh mục trên trang này.</p>}
          <table className="table">
            <thead>
              <tr>
                <th>Tên</th>
                <th>Trạng thái</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {(data?.items ?? []).map((c) => (
                <tr key={c.id}>
                  <td>
                    <strong>{c.name}</strong>
                    <div className="muted" style={{ fontSize: ".75rem" }}>{c.description}</div>
                  </td>
                  <td>
                    <span className={`badge-status ${c.status}`}>{itemStatusLabel(c.status)}</span>
                  </td>
                  <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                    <Button
                      variant="ghost"
                      style={{ fontSize: ".8rem" }}
                      onClick={() => {
                        if (catForm.formState.isDirty && !window.confirm("Bỏ các thay đổi chưa lưu của danh mục?")) return;
                        setEditingId(c.id);
                        catForm.reset({
                          name: c.name,
                          description: c.description ?? "",
                          status: c.status === "INACTIVE" ? "INACTIVE" : "ACTIVE",
                        });
                      }}
                    >
                      Sửa
                    </Button>{" "}
                    <Button
                      variant="secondary"
                      style={{ fontSize: ".8rem" }}
                      onClick={() => {
                        if (activeCat?.id === c.id) return;
                        if (specForm.formState.isDirty && !window.confirm("Bỏ thuộc tính chưa lưu?")) return;
                        setEditingSpec(null);
                        specForm.reset(emptySpec);
                        setActiveCat(c);
                      }}
                    >
                      Thuộc tính
                    </Button>{" "}
                    <Button
                      variant="ghost"
                      style={{ fontSize: ".8rem", color: "var(--danger)" }}
                      disabled={deleteCategory.isPending}
                      aria-label={`Xóa danh mục ${c.name}`}
                      onClick={() =>
                        confirmModal.request(
                          `Xóa danh mục “${c.name}”? (Chỉ xóa được khi chưa có sản phẩm nào thuộc danh mục này.)`,
                          () => void removeCategory(c),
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
          <AdminPagination page={page} pageSize={pageSize} total={data?.total} onPageChange={setPage} />
        </div>

        <div>
          <Card>
            <SectionHeader
              title={activeCat ? `Thuộc tính mẫu — ${activeCat.name}` : "Thuộc tính mẫu"}
            />
            {!activeCat ? (
              <EmptyState
                text="Chọn một danh mục bên trái để xem thuộc tính."
                icon={<Folder size={28} />}
              />
            ) : (
              <>
                {specs.length > 0 ? (
                  <div style={{ marginBottom: "1rem" }}>
                    {specs.map((s) => (
                      <div key={s.id} className="spec-def-row">
                        <div className="sd-name">
                          <strong>{s.name}</strong>{" "}
                          {s.unit ? <span className="muted">({s.unit})</span> : null}
                          <span className="muted" style={{ fontSize: ".76rem" }}> · Mã: {s.code}</span>{" "}
                          {s.is_filterable ? <Chip tone="accent">Lọc được</Chip> : null}
                        </div>
                        <div style={{ display: "flex", gap: "0.25rem", alignItems: "center" }}>
                          <button
                            type="button"
                            title={`Sửa thuộc tính ${s.name}`}
                            aria-label={`Sửa thuộc tính ${s.name}`}
                            onClick={() => {
                              setEditingSpec(s);
                              specForm.reset({
                                code: s.code,
                                name: s.name,
                                unit: s.unit ?? "",
                                is_filterable: s.is_filterable,
                              });
                            }}
                            style={{ background: "none", border: "none", cursor: "pointer", color: "var(--muted)", padding: "0.2rem" }}
                          >
                            <Pencil size={14} />
                          </button>
                          <button
                            type="button"
                            title={`Xóa thuộc tính ${s.name}`}
                            aria-label={`Xóa thuộc tính ${s.name}`}
                            disabled={deleteSpec.isPending}
                            onClick={() =>
                              confirmModal.request(
                                `Xóa thuộc tính “${s.name}”? Các giá trị thông số liên quan trên biến thể cũng sẽ bị xóa.`,
                                () => void removeSpec(s.id, s.name),
                              )
                            }
                            style={{ background: "none", border: "none", cursor: "pointer", color: "var(--danger)", padding: "0.2rem" }}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : null}

                <form onSubmit={specForm.handleSubmit(submitSpec)} noValidate>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                    <strong style={{ fontSize: "0.9rem" }}>
                      {editingSpec ? `Sửa thuộc tính: ${editingSpec.name}` : "Thêm thuộc tính mới"}
                    </strong>
                    {editingSpec ? (
                      <Button
                        type="button"
                        variant="ghost"
                        style={{ fontSize: "0.8rem" }}
                        onClick={() => {
                          setEditingSpec(null);
                          specForm.reset(emptySpec);
                        }}
                      >
                        Hủy sửa
                      </Button>
                    ) : null}
                  </div>
                  <div className="form-grid-2">
                    <FormField label="Mã *" error={specForm.formState.errors.code?.message}>
                      <input {...specForm.register("code")} placeholder="ram_gb" />
                    </FormField>
                    <FormField label="Tên *" error={specForm.formState.errors.name?.message}>
                      <input {...specForm.register("name")} placeholder="RAM" />
                    </FormField>
                    <FormField label="Đơn vị" error={specForm.formState.errors.unit?.message}>
                      <input {...specForm.register("unit")} placeholder="GB" />
                    </FormField>
                    <FormField label="">
                      <label style={{ display: "flex", alignItems: "center", gap: ".4rem" }}>
                        <input type="checkbox" {...specForm.register("is_filterable")} />
                        Cho phép lọc
                      </label>
                    </FormField>
                  </div>
                  <div style={{ marginTop: "1rem" }}>
                    <Button
                      variant="primary"
                      type="submit"
                      disabled={createSpec.isPending || patchSpec.isPending}
                    >
                      {editingSpec ? <><Check size={14} /> Lưu thuộc tính</> : <><Plus size={14} /> Thêm thuộc tính</>}
                    </Button>
                  </div>
                </form>
              </>
            )}
          </Card>
        </div>
      </div>
      {confirmModal.node}
    </div>
  );
}
