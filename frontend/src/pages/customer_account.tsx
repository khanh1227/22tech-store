import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { MapPin, Package, ShoppingCart, Plus, ChevronRight, Pencil, Trash2, Star } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAddressesQuery,
  useChangePasswordMutation,
  useDeleteAddressMutation,
  usePatchMeMutation,
  useRequestVerifyEmailMutation,
  useUpdateAddressMutation,
} from "../api/auth";
import { useMyOrdersQuery } from "../api/orders";
import { useToast } from "../lib/toast";
import {
  createChangePasswordSchema,
  profileSchema,
} from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import {
  Card,
  Button,
  Alert,
  Chip,
  FormField,
  SectionHeader,
  PageHeader,
  useConfirm,
} from "../components";
import { AddressModal } from "../components/AddressModal";
import type { Address } from "../lib/types";
import { formatVnd, orderStatusLabel } from "../lib/formatters";
import { getProvinceName } from "../lib/vnProvinces";
import { Spinner, EmptyState } from "./shared";

type ProfileValues = z.infer<typeof profileSchema>;

export function AccountPage() {
  const { token, user, logoutAll } = useAuth();
  const { push } = useToast();
  const patchMe = usePatchMeMutation();
  const requestVerify = useRequestVerifyEmailMutation();
  const changePw = useChangePasswordMutation();

  const changePwSchema = useMemo(
    () => createChangePasswordSchema(user?.email),
    [user?.email],
  );
  type ChangePwValues = z.infer<typeof changePwSchema>;

  const profileForm = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    values: {
      full_name: user?.full_name ?? "",
      phone: user?.phone ?? "",
    },
  });

  const pwForm = useForm<ChangePwValues>({
    resolver: zodResolver(changePwSchema),
    defaultValues: { current_password: "", new_password: "", confirm_password: "" },
  });

  async function onSaveProfile(values: ProfileValues) {
    if (!token) return;
    try {
      await patchMe.mutateAsync({
        full_name: values.full_name,
        phone: values.phone ?? "",
      });
      push("success", "Đã lưu hồ sơ.");
    } catch (e) {
      push("error", applyServerFieldErrors(e, profileForm.setError, ["full_name", "phone"]));
    }
  }

  async function sendVerifyEmail() {
    if (!token) return;
    try {
      await requestVerify.mutateAsync();
      push("success", "Đã gửi email xác minh.");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  async function onSubmitPasswordChange(values: ChangePwValues) {
    if (!token) return;
    try {
      await changePw.mutateAsync({
        current_password: values.current_password,
        new_password: values.new_password,
      });
      push("success", "Đổi mật khẩu thành công. Vui lòng đăng nhập lại.");
      pwForm.reset();
      await logoutAll();
    } catch (err) {
      push(
        "error",
        applyServerFieldErrors(err, pwForm.setError, ["current_password", "new_password"]),
      );
    }
  }

  const initials = (user?.full_name ?? "?")
    .split(" ")
    .map((w) => w[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);

  return (
    <div className="page">
      <PageHeader title="Tài khoản" crumbs={[{ label: "Trang chủ", to: "/" }, { label: "Tài khoản" }]} />
      <div className="account-grid">
        <div className="account-profile">
          <div className="account-avatar">{initials}</div>
          <div className="account-name">{user?.full_name}</div>
          <div className="account-email">{user?.email}</div>
          <div className="account-role">
            <Chip tone="accent">{user?.role}</Chip>
          </div>
          <div style={{ marginTop: "var(--sp-4)", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
            <Link to="/account/addresses" style={{ fontSize: "0.85rem", display: "flex", alignItems: "center", gap: "0.4rem" }}>
              <MapPin size={14} /> Địa chỉ
            </Link>
            <Link to="/orders" style={{ fontSize: "0.85rem", display: "flex", alignItems: "center", gap: "0.4rem" }}>
              <Package size={14} /> Đơn hàng
            </Link>
            <Link to="/cart" style={{ fontSize: "0.85rem", display: "flex", alignItems: "center", gap: "0.4rem" }}>
              <ShoppingCart size={14} /> Giỏ hàng
            </Link>
          </div>
        </div>

        <div className="stack">
          <Card>
            <SectionHeader title="Thông tin cá nhân" />
            <form onSubmit={profileForm.handleSubmit(onSaveProfile)} className="stack" noValidate>
              <FormField label="Họ và tên" error={profileForm.formState.errors.full_name?.message}>
                <input {...profileForm.register("full_name")} />
              </FormField>
              <FormField label="Số điện thoại" error={profileForm.formState.errors.phone?.message}>
                <input {...profileForm.register("phone")} />
              </FormField>
              <div className="muted" style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                <span>Email: {user?.email} (không thể đổi)</span>
                {user?.email_verified_at ? (
                  <Chip tone="ok">Đã xác minh</Chip>
                ) : (
                  <>
                    <Chip tone="warn">Chưa xác minh</Chip>
                    <Button
                      type="button"
                      variant="outline"
                      style={{ fontSize: "0.78rem", padding: "0.2rem 0.5rem" }}
                      onClick={sendVerifyEmail}
                      disabled={requestVerify.isPending}
                    >
                      Gửi lại xác minh
                    </Button>
                  </>
                )}
              </div>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <Button variant="primary" type="submit" disabled={patchMe.isPending}>
                  Cập nhật
                </Button>
                <Button type="button" variant="secondary" onClick={() => logoutAll()}>
                  Đăng xuất mọi thiết bị
                </Button>
              </div>
            </form>
          </Card>

          <Card>
            <SectionHeader title="Đổi mật khẩu" />
            <form onSubmit={pwForm.handleSubmit(onSubmitPasswordChange)} className="stack" noValidate>
              <FormField
                label="Mật khẩu hiện tại"
                error={pwForm.formState.errors.current_password?.message}
              >
                <input type="password" {...pwForm.register("current_password")} />
              </FormField>
              <FormField
                label="Mật khẩu mới"
                hint="Tối thiểu 10 ký tự, gồm chữ cái và chữ số"
                error={pwForm.formState.errors.new_password?.message}
              >
                <input type="password" {...pwForm.register("new_password")} />
              </FormField>
              <FormField
                label="Xác nhận mật khẩu mới"
                error={pwForm.formState.errors.confirm_password?.message}
              >
                <input type="password" {...pwForm.register("confirm_password")} />
              </FormField>
              <div>
                <Button variant="primary" type="submit" disabled={changePw.isPending}>
                  {changePw.isPending ? "Đang cập nhật…" : "Đổi mật khẩu"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
}

export function AddressesPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const { data, isLoading, isError, refetch } = useAddressesQuery();
  const deleteAddress = useDeleteAddressMutation();
  const updateAddress = useUpdateAddressMutation();
  const [editor, setEditor] = useState<Address | "new" | null>(null);
  const { request: confirmRemove, node: confirmDialog } = useConfirm();

  async function remove(address: Address) {
    if (!token) return;
    try {
      await deleteAddress.mutateAsync(address.id);
      push("success", "Đã xoá địa chỉ.");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  async function setDefault(address: Address) {
    if (!token || address.is_default) return;
    try {
      await updateAddress.mutateAsync({ id: address.id, data: { is_default: true } });
      push("success", "Đã đặt làm địa chỉ mặc định.");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  const sortedAddresses = useMemo(
    () => [...(data ?? [])].sort((a, b) => Number(b.is_default) - Number(a.is_default)),
    [data],
  );

  return (
    <div className="page page-compact">
      <PageHeader
        title="Sổ địa chỉ nhận hàng"
        crumbs={[{ label: "Tài khoản", to: "/account" }, { label: "Địa chỉ" }]}
        subtitle={sortedAddresses.length > 0 ? `${sortedAddresses.length} địa chỉ đã lưu` : undefined}
        action={
          <Button variant="primary" onClick={() => setEditor("new")}>
            <Plus size={14} /> Thêm địa chỉ mới
          </Button>
        }
      />

      {editor && <AddressModal address={editor === "new" ? undefined : editor} onClose={() => setEditor(null)} />}
      {confirmDialog}

      {isLoading ? <Spinner /> : null}
      {isError && <Alert>Không tải được địa chỉ. <Button variant="secondary" onClick={() => void refetch()}>Thử lại</Button></Alert>}
      {sortedAddresses.length === 0 && !isLoading && !isError ? (
        <EmptyState text="Bạn chưa lưu địa chỉ nhận hàng nào." icon={<MapPin size={28} />}>
          <Button variant="primary" onClick={() => setEditor("new")}>
            <Plus size={14} /> Thêm địa chỉ đầu tiên
          </Button>
        </EmptyState>
      ) : null}

      <div className="stack">
        {sortedAddresses.map((a) => {
          const provName = getProvinceName(a.province_code);
          return (
            <div key={a.id} className={`address-row ${a.is_default ? "address-card-default" : ""}`}>
              <div className="address-info">
                <div className="address-meta-line">
                  <strong>{a.recipient_name}</strong>
                  <span className="muted">·</span>
                  <span>{a.phone}</span>
                  {a.is_default ? <Chip tone="accent">Mặc định</Chip> : null}
                  {provName ? (
                    <Chip tone="neutral">
                      {provName}
                      {a.province_code && provName !== a.province_code ? ` (${a.province_code})` : ""}
                    </Chip>
                  ) : null}
                </div>
                <div className="address-full-line">
                  <MapPin size={14} style={{ flex: "none", marginTop: 2 }} />
                  <span>{a.full_address}</span>
                </div>
              </div>
              <div className="address-actions">
                {!a.is_default ? (
                  <Button
                    variant="secondary"
                    className="btn-sm"
                    disabled={updateAddress.isPending}
                    onClick={() => void setDefault(a)}
                  >
                    <Star size={13} /> Đặt mặc định
                  </Button>
                ) : null}
                <Button
                  variant="outline"
                  className="btn-sm"
                  onClick={() => setEditor(a)}
                  aria-label={`Sửa địa chỉ ${a.full_address}`}
                >
                  <Pencil size={13} /> Sửa
                </Button>
                <Button
                  variant="ghost"
                  className="btn-sm"
                  onClick={() => confirmRemove(`Xóa địa chỉ “${a.full_address}”?`, () => void remove(a))}
                  disabled={deleteAddress.isPending}
                  aria-label={`Xóa địa chỉ ${a.full_address}`}
                >
                  <Trash2 size={13} /> Xóa
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function OrdersPage() {
  const { token } = useAuth();
  const { data, isLoading } = useMyOrdersQuery(1);

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">
          Vui lòng <Link to="/login">đăng nhập</Link>.
        </Alert>
      </div>
    );

  return (
    <div className="page">
      <PageHeader title="Lịch sử đơn hàng" crumbs={[{ label: "Tài khoản", to: "/account" }, { label: "Đơn hàng" }]} />
      {isLoading ? <Spinner /> : null}
      {(data?.items ?? []).length === 0 && !isLoading ? (
        <EmptyState text="Chưa có đơn hàng." icon={<Package size={28} />} />
      ) : null}
      <div className="order-list">
        {(data?.items ?? []).map((o) => (
          <Link to={`/orders/${o.id}`} key={o.id} className="order-row">
            <div>
              <div className="order-code">{o.order_code}</div>
              <div className="order-date">{new Date(o.created_at).toLocaleDateString("vi-VN")}</div>
            </div>
            <span className={`badge-status ${o.status}`}>{orderStatusLabel(o.status)}</span>
            <div className="order-total">{formatVnd(o.total_amount_vnd)}</div>
            <span className="muted" style={{ fontSize: "0.8rem" }}>
              Xem <ChevronRight size={12} />
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}
