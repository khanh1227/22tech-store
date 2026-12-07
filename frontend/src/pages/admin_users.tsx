import type { User } from "../lib/types";
import { useAdminRolesQuery } from "../api/admin";
import { AdminListFilters, AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import { Modal, useConfirm } from "../components";
import { Pencil, X, Plus, Lock, Unlock } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useAuth } from "../lib/auth";
import {
  useAdminCreateUserMutation,
  useAdminPatchUserMutation,
  useAdminUsersQuery,
} from "../api/admin";
import { adminUserCreateSchema, adminUserUpdateSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { staffRoleLabel, userRoleLabel, userStatusLabel } from "../lib/formatters";
import { useToast } from "../lib/toast";
import {
  Card,
  Button,
  Alert,
  Chip,
  FormField,
  SectionHeader,
  PageHeader,
} from "../components";
import { EmptyState, Spinner } from "./shared";

type CreateUserValues = z.infer<typeof adminUserCreateSchema>;
type UpdateUserValues = z.infer<typeof adminUserUpdateSchema>;

function UserEditorModal({ user, onClose }: { user: User; onClose: () => void }) {
  const roles = useAdminRolesQuery();
  const patch = useAdminPatchUserMutation();
  const { push } = useToast();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isDirty },
  } = useForm<UpdateUserValues>({
    resolver: zodResolver(adminUserUpdateSchema),
    defaultValues: {
      full_name: user.full_name,
      phone: user.phone ?? "",
      staff_role_id: user.staff_role_id ?? "",
    },
  });
  useAdminUnsavedChanges(isDirty);

  async function onSubmit(values: UpdateUserValues) {
    try {
      await patch.mutateAsync({
        id: user.id,
        data: {
          full_name: values.full_name,
          phone: values.phone ? values.phone : null,
          ...(user.role === "STAFF" ? { staff_role_id: values.staff_role_id || null } : {}),
        },
      });
      push("success", "Đã cập nhật thông tin người dùng.");
      onClose();
    } catch (e) {
      push("error", applyServerFieldErrors(e, setError, ["full_name", "phone", "staff_role_id"]));
    }
  }

  return (
    <Modal
      open
      onClose={() => {
        if (!isDirty || window.confirm("Bỏ thay đổi người dùng chưa lưu?")) onClose();
      }}
      title={`Chỉnh sửa · ${user.email}`}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="stack" noValidate>
        <FormField label="Họ và tên *" error={errors.full_name?.message}>
          <input {...register("full_name")} />
        </FormField>
        <FormField label="Số điện thoại" error={errors.phone?.message}>
          <input {...register("phone")} placeholder="0901234567" />
        </FormField>
        {user.role === "STAFF" && (
          <FormField label="Vai trò nhân viên" error={errors.staff_role_id?.message}>
            <select {...register("staff_role_id")} disabled={!roles.data}>
              <option value="">Mặc định (Quản lý cửa hàng)</option>
              {roles.data?.roles.map((role) => (
                <option key={role.id} value={role.id}>
                  {role.name}
                </option>
              ))}
            </select>
          </FormField>
        )}
        {roles.error ? <Alert kind="error">{roles.error.message}</Alert> : null}
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              if (!isDirty || window.confirm("Bỏ thay đổi người dùng chưa lưu?")) onClose();
            }}
          >
            Hủy
          </Button>
          <Button type="submit" disabled={patch.isPending || (user.role === "STAFF" && !roles.data)}>
            {patch.isPending ? "Đang lưu…" : "Lưu thay đổi"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function AdminUsersPage() {
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const { token, user: currentUser } = useAuth();
  const { push } = useToast();
  const confirmModal = useConfirm();
  const { params, page, setFilters, setPage } = useAdminListFilters();
  const pageSize = 20;
  const [showCreate, setShowCreate] = useState(false);

  const { data, isLoading, error } = useAdminUsersQuery({
    page, page_size: pageSize, search: params.search, role: params.role, status: params.status,
  });
  const createUser = useAdminCreateUserMutation();
  const patchUser = useAdminPatchUserMutation();

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isDirty },
  } = useForm<CreateUserValues>({
    resolver: zodResolver(adminUserCreateSchema),
    defaultValues: {
      full_name: "",
      email: "",
      password: "",
      role: "CUSTOMER",
      phone: "",
    },
  });

  useAdminUnsavedChanges(showCreate && isDirty);

  async function onCreate(values: CreateUserValues) {
    if (!token) return;
    try {
      await createUser.mutateAsync({
        full_name: values.full_name,
        email: values.email,
        password: values.password,
        role: values.role,
        phone: values.phone || null,
      });
      push("success", "Đã tạo người dùng.");
      setShowCreate(false);
      reset();
    } catch (e) {
      push(
        "error",
        applyServerFieldErrors(e, setError, ["full_name", "email", "password", "role", "phone"]),
      );
    }
  }

  async function toggleLock(u: User) {
    try {
      await patchUser.mutateAsync({
        id: u.id,
        data: { status: u.status === "ACTIVE" ? "LOCKED" : "ACTIVE" },
      });
      push("success", u.status === "ACTIVE" ? `Đã khóa tài khoản ${u.email}.` : `Đã mở khóa ${u.email}.`);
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
        title="Người dùng"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Người dùng" }]}
        subtitle={data ? `${data.total} người dùng` : undefined}
        action={
          <Button variant="primary" onClick={() => {
            if (showCreate && isDirty && !window.confirm("Bỏ thông tin người dùng chưa lưu?")) return;
            if (showCreate) reset();
            setShowCreate(!showCreate);
          }}>
            {showCreate ? (
              <>
                <X size={14} /> Đóng
              </>
            ) : (
              <>
                <Plus size={14} /> Tạo người dùng
              </>
            )}
          </Button>
        }
      />

      {showCreate ? (
        <Card style={{ marginBottom: "var(--sp-4)" }}>
          <SectionHeader title="Tạo người dùng mới" />
          <form onSubmit={handleSubmit(onCreate)} className="stack" noValidate>
            <div className="grid-2">
              <FormField label="Họ và tên *" error={errors.full_name?.message}>
                <input {...register("full_name")} />
              </FormField>
              <FormField label="Email *" error={errors.email?.message}>
                <input type="email" {...register("email")} />
              </FormField>
              <FormField
                label="Mật khẩu *"
                hint="Tối thiểu 10 ký tự, gồm chữ cái và chữ số"
                error={errors.password?.message}
              >
                <input type="password" {...register("password")} />
              </FormField>
              <FormField label="Số điện thoại" error={errors.phone?.message}>
                <input {...register("phone")} placeholder="0901234567" />
              </FormField>
              <FormField label="Vai trò" error={errors.role?.message}>
                <select {...register("role")}>
                  <option value="CUSTOMER">Khách hàng</option>
                  <option value="STAFF">Nhân viên</option>
                </select>
              </FormField>
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <Button type="submit" variant="primary" disabled={createUser.isPending}>
                Tạo người dùng
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      <AdminListFilters search={params.search ?? ""} placeholder="Họ tên, email hoặc số điện thoại"
        onSearch={(search) => setFilters({ search })}
        onClear={() => setFilters({ search: undefined, role: undefined, status: undefined })}>
        <FormField label="Vai trò">
          <select value={params.role ?? ""} onChange={(event) => setFilters({ role: event.target.value })}>
            <option value="">Tất cả vai trò</option>
            <option value="CUSTOMER">Khách hàng</option>
            <option value="STAFF">Nhân viên</option>
            <option value="ADMIN">Quản trị viên</option>
          </select>
        </FormField>
        <FormField label="Trạng thái">
          <select value={params.status ?? ""} onChange={(event) => setFilters({ status: event.target.value })}>
            <option value="">Tất cả trạng thái</option>
            <option value="ACTIVE">Đang hoạt động</option>
            <option value="LOCKED">Đã khóa</option>
          </select>
        </FormField>
      </AdminListFilters>

      {error && <Alert kind="error">{error.message}</Alert>}
      {isLoading ? <Spinner /> : null}
      {data?.items.length === 0 && <EmptyState text="Không tìm thấy người dùng trên trang này." />}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Email</th>
              <th>Họ tên / SĐT</th>
              <th>Vai trò</th>
              <th>Trạng thái</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {data?.items.map((u) => (
              <tr key={u.id}>
                <td style={{ fontFamily: "monospace", fontSize: "0.85rem" }}>{u.email}</td>
                <td>
                  <div>{u.full_name}</div>
                  {u.phone ? <div className="muted" style={{ fontSize: "0.78rem" }}>{u.phone}</div> : null}
                </td>
                <td>
                  <Chip
                    tone={
                      u.role === "ADMIN"
                        ? "danger"
                        : u.role === "STAFF"
                          ? "accent"
                          : "neutral"
                    }
                  >
                    {userRoleLabel(u.role)}
                  </Chip>
                  {u.role === "STAFF" && (
                    <div className="muted" style={{ fontSize: "0.78rem", marginTop: "0.2rem" }}>
                      {staffRoleLabel(u.staff_role_code)}
                    </div>
                  )}
                </td>
                <td>
                  <span className={`badge-status ${u.status}`}>{userStatusLabel(u.status)}</span>
                </td>
                <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                  <Button
                    variant="secondary"
                    style={{ fontSize: "0.8rem", padding: "0.3rem 0.6rem", marginRight: "0.4rem" }}
                    onClick={() => setEditingUser(u)}
                  >
                    <Pencil size={14} /> Sửa
                  </Button>
                  <Button
                    variant={u.status === "ACTIVE" ? "danger" : "primary"}
                    style={{ fontSize: "0.8rem", padding: "0.3rem 0.6rem" }}
                    disabled={patchUser.isPending || u.id === currentUser?.id}
                    title={u.id === currentUser?.id ? "Không thể tự khóa tài khoản đang đăng nhập" : undefined}
                    onClick={() => {
                      if (u.status === "ACTIVE") {
                        confirmModal.request(
                          `Khóa tài khoản “${u.email}”? Người dùng này sẽ bị thu hồi phiên đăng nhập ngay lập tức.`,
                          () => void toggleLock(u),
                        );
                      } else {
                        void toggleLock(u);
                      }
                    }}
                  >
                    {u.status === "ACTIVE" ? (
                      <>
                        <Lock size={14} /> Khóa
                      </>
                    ) : (
                      <>
                        <Unlock size={14} /> Mở khóa
                      </>
                    )}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <AdminPagination page={page} pageSize={pageSize} total={data?.total} onPageChange={setPage} />
      {editingUser && <UserEditorModal user={editingUser} onClose={() => setEditingUser(null)} />}
      {confirmModal.node}
    </div>
  );
}
