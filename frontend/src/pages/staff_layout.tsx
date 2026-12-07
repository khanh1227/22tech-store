import { type ReactNode } from "react";
import { matchPath, Outlet, useLocation } from "react-router-dom";
import {
  BarChart3,
  Package,
  Coins,
  ClipboardList,
  Inbox,
  TrendingUp,
  Tag,
  Users,
  SlidersHorizontal,
  AlertTriangle,
  Truck,
  FileText,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import { hasPermission, routePermissions } from "../lib/permissions";
import { SidebarLayout } from "../components";
import { AdminDraftContext, useAdminDraftGuard } from "../components/admin/AdminUnsavedChanges";
import { useFeatures } from "../api/features";
import { COUNTER_DISABLED_MESSAGE } from "../disabledFeature";

const counterDisabled = { note: "Chưa hỗ trợ", title: COUNTER_DISABLED_MESSAGE };

export const STAFF_NAV = [
  { label: "Tổng quan", to: "/staff", icon: <BarChart3 size={16} /> },
  { label: "Đơn hàng", to: "/staff/orders", icon: <Package size={16} /> },
  { label: "Bán tại quầy", to: "/staff/counter-sale", icon: <Coins size={16} /> },
  { label: "Tồn kho", to: "/staff/inventory", icon: <ClipboardList size={16} /> },
  { label: "Phiếu nhập", to: "/staff/receipts", icon: <Inbox size={16} /> },
];

export const ADMIN_NAV = [
  { label: "Tổng quan", to: "/admin", icon: <TrendingUp size={16} /> },
  { label: "Sản phẩm", to: "/admin/products", icon: <Tag size={16} /> },
  { label: "Điều chỉnh kho", to: "/admin/inventory/adjustments", icon: <SlidersHorizontal size={16} /> },
  { label: "Phí vận chuyển", to: "/admin/shipping-rules", icon: <Truck size={16} /> },
  { label: "Người dùng", to: "/admin/users", icon: <Users size={16} /> },
  { label: "Báo cáo", to: "/admin/reports", icon: <BarChart3 size={16} /> },
  { label: "Nhật ký thao tác", to: "/admin/audit-events", icon: <FileText size={16} /> },
  { label: "Nhật ký lỗi", to: "/admin/error-logs", icon: <AlertTriangle size={16} /> },
];

export function StaffLayout({
  children,
  activePath,
}: {
  children: ReactNode;
  activePath: string;
}) {
  const { user } = useAuth();
  const { data: features } = useFeatures();
  const navItems = [...STAFF_NAV, ...(user?.role === "STAFF" ? ADMIN_NAV.filter((n) => routePermissions[n.to]) : [])]
    .filter((n) => !routePermissions[n.to] || hasPermission(user, routePermissions[n.to])).map((n) => ({
    ...n,
    active: activePath === n.to,
    disabled: n.to === "/staff/counter-sale" && !features?.counter_sale ? counterDisabled : undefined,
  }));
  return (
    <SidebarLayout navItems={navItems} title="Nhân viên">
      {children}
    </SidebarLayout>
  );
}

export function AdminLayout() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const { register, confirmNavigation } = useAdminDraftGuard();
  const { data: features } = useFeatures();
  const navItems = [...(user?.role === "STAFF" ? STAFF_NAV : []), ...ADMIN_NAV]
    .filter((n) => user?.role === "ADMIN" || n.to === "/staff" || (routePermissions[n.to] && hasPermission(user, routePermissions[n.to])))
    .map((n) => ({
      ...n,
      active: !!matchPath({ path: n.to, end: true }, pathname),
      disabled: n.to === "/staff/counter-sale" && !features?.counter_sale ? counterDisabled : undefined,
    }));
  return (
    <AdminDraftContext.Provider value={register}>
      <SidebarLayout navItems={navItems} title="Quản trị" className="admin-layout" confirmNavigation={confirmNavigation}>
        <Outlet />
        <footer className="muted" style={{ marginTop: "var(--sp-5)", fontSize: "0.8rem" }}>Phiên bản {import.meta.env.VITE_APP_VERSION || "dev"}</footer>
      </SidebarLayout>
    </AdminDraftContext.Provider>
  );
}

export { useAuth };
