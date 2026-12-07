import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { routePermissions } from "./lib/permissions";
import { Seo } from "./components/storefront/Seo";
import { RoleRoute } from "./routes/RoleRoute";
import AppHeader from "./components/layout/AppHeader";
import { ErrorBoundary } from "./components/feedback/ErrorBoundary";
import { ChatWidget } from "./components/chat/ChatWidget";
import { setSessionExpiredHandler } from "./lib/auth";
import { ProductListPage } from "./pages/storefront_list";
import { AdminLayout } from "./pages/staff_layout";
import { NotFoundPage, ServerErrorPage } from "./pages/error_pages";
import { Spinner } from "./pages/shared";
import "./styles.css";

const ProductDetailPage = lazy(() =>
  import("./pages/storefront_detail").then((m) => ({ default: m.ProductDetailPage })),
);
const LoginPage = lazy(() =>
  import("./pages/auth").then((m) => ({ default: m.LoginPage })),
);
const RegisterPage = lazy(() =>
  import("./pages/auth").then((m) => ({ default: m.RegisterPage })),
);
const ForgotPasswordPage = lazy(() =>
  import("./pages/auth_recovery").then((m) => ({ default: m.ForgotPasswordPage })),
);
const ResetPasswordPage = lazy(() =>
  import("./pages/auth_recovery").then((m) => ({ default: m.ResetPasswordPage })),
);
const VerifyEmailPage = lazy(() =>
  import("./pages/auth_recovery").then((m) => ({ default: m.VerifyEmailPage })),
);
const AccountPage = lazy(() =>
  import("./pages/customer_account").then((m) => ({ default: m.AccountPage })),
);
const AddressesPage = lazy(() =>
  import("./pages/customer_account").then((m) => ({ default: m.AddressesPage })),
);
const OrdersPage = lazy(() =>
  import("./pages/customer_account").then((m) => ({ default: m.OrdersPage })),
);
const OrderDetailPage = lazy(() =>
  import("./pages/order_detail").then((m) => ({ default: m.OrderDetailPage })),
);
const CartPage = lazy(() =>
  import("./pages/cart").then((m) => ({ default: m.CartPage })),
);
const CheckoutPage = lazy(() =>
  import("./pages/checkout").then((m) => ({ default: m.CheckoutPage })),
);
const PaymentResultPage = lazy(() =>
  import("./pages/payment").then((m) => ({ default: m.PaymentResultPage })),
);
const SimulatedPaymentPage = lazy(() =>
  import("./pages/payment").then((m) => ({ default: m.SimulatedPaymentPage })),
);

const StaffHome = lazy(() =>
  import("./pages/staff").then((m) => ({ default: m.StaffHome })),
);
const StaffOrdersPage = lazy(() =>
  import("./pages/staff").then((m) => ({ default: m.StaffOrdersPage })),
);
const StaffOrderDetailPage = lazy(() =>
  import("./pages/staff_order_detail").then((m) => ({ default: m.StaffOrderDetailPage })),
);
const CounterSalePage = lazy(() =>
  import("./pages/staff_counter").then((m) => ({ default: m.CounterSalePage })),
);
const InventoryPage = lazy(() =>
  import("./pages/staff_inventory").then((m) => ({ default: m.InventoryPage })),
);
const ReceiptsPage = lazy(() =>
  import("./pages/staff_rece").then((m) => ({ default: m.ReceiptsPage })),
);
const ReceiptDetailPage = lazy(() =>
  import("./pages/staff_rece").then((m) => ({ default: m.ReceiptDetailPage })),
);
const NewReceiptPage = lazy(() =>
  import("./pages/staff_rece").then((m) => ({ default: m.NewReceiptPage })),
);

const ShippingRulesPage = lazy(() => import("./pages/admin_shipping_rules"));
const StaffRolesPage = lazy(() => import("./pages/admin_staff_roles"));

const AdminHome = lazy(() =>
  import("./pages/admin_home").then((m) => ({ default: m.AdminHome })),
);
const AdminProductsPage = lazy(() =>
  import("./pages/admin_products").then((m) => ({ default: m.AdminProductsPage })),
);
const AdminUsersPage = lazy(() =>
  import("./pages/admin_users").then((m) => ({ default: m.AdminUsersPage })),
);
const AdminCategoriesPage = lazy(() =>
  import("./pages/admin_categories").then((m) => ({ default: m.AdminCategoriesPage })),
);
const AdminAdjustmentsPage = lazy(() =>
  import("./pages/admin_adjustments").then((m) => ({ default: m.AdminAdjustmentsPage })),
);
const ReportsPage = lazy(() =>
  import("./pages/admin_reports_page").then((m) => ({ default: m.ReportsPage })),
);
const AdminErrorLogsPage = lazy(() =>
  import("./pages/admin_error_logs").then((m) => ({ default: m.AdminErrorLogsPage })),
);
const AdminPaymentReviewsPage = lazy(() =>
  import("./pages/admin_payment_reviews").then((m) => ({ default: m.AdminPaymentReviewsPage })),
);
const AdminAuditLogsPage = lazy(() =>
  import("./pages/admin_audit_logs").then((m) => ({ default: m.AdminAuditLogsPage })),
);

function RouteFallback() {
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: "3rem 1rem" }}>
      <Spinner />
    </div>
  );
}

function RouteContent() {
  const { pathname } = useLocation();
  return (
    <ErrorBoundary key={pathname}>
      <Suspense fallback={<RouteFallback />}>
        <Outlet />
      </Suspense>
    </ErrorBoundary>
  );
}

export function AppRoutes() {
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    setSessionExpiredHandler(() => {
      if (location.pathname === "/login") return;
      const returnUrl = `${location.pathname}${location.search}`;
      navigate(`/login?next=${encodeURIComponent(returnUrl)}`, {
        replace: true,
        state: { from: returnUrl },
      });
    });
    return () => setSessionExpiredHandler(null);
  }, [location.pathname, location.search, navigate]);

  const publicMetadata = /^\/(?:$|products(?:\/[^/]+)?$|cart$|login$|register$|forgot-password$|reset-password$|verify-email$|payment-result$)/.test(location.pathname);
  const privateTitle = location.pathname.startsWith("/admin") ? "Quản trị"
    : location.pathname.startsWith("/staff") ? "Nhân viên"
    : location.pathname === "/checkout" ? "Thanh toán"
    : location.pathname.startsWith("/orders") ? "Đơn hàng"
    : location.pathname.startsWith("/account") ? "Tài khoản" : "22Tech";
  return (
    <>
      {!publicMetadata && <><title>{privateTitle === "22Tech" ? privateTitle : privateTitle + " | 22Tech"}</title><meta name="robots" content="noindex" /></>}
      <a className="skip-link" href="#main-content">Đến nội dung chính</a>
      <AppHeader />
      <main id="main-content" tabIndex={-1}>
        <Routes>
          <Route element={<RouteContent />}>
            <Route path="/" element={<ProductListPage />} />
            <Route path="/products" element={<ProductListPage />} />
            <Route path="/products/:id" element={<ProductDetailPage />} />
            <Route path="/login" element={<><Seo title="Đăng nhập" description="Đăng nhập vào tài khoản 22Tech." path="/login" /><LoginPage /></>} />
            <Route path="/register" element={<><Seo title="Đăng ký" description="Tạo tài khoản mua sắm tại 22Tech." path="/register" /><RegisterPage /></>} />
            <Route path="/forgot-password" element={<><Seo title="Quên mật khẩu" description="Yêu cầu đặt lại mật khẩu tài khoản 22Tech." path="/forgot-password" /><ForgotPasswordPage /></>} />
            <Route path="/reset-password" element={<><Seo title="Đặt lại mật khẩu" description="Cập nhật mật khẩu tài khoản 22Tech." path="/reset-password" /><ResetPasswordPage /></>} />
            <Route path="/verify-email" element={<><Seo title="Xác minh email" description="Xác minh email tài khoản 22Tech." path="/verify-email" /><VerifyEmailPage /></>} />
            <Route path="/account" element={<RoleRoute roles={["CUSTOMER", "STAFF", "ADMIN"]}><AccountPage /></RoleRoute>} />
            <Route path="/account/addresses" element={<RoleRoute roles={["CUSTOMER", "STAFF", "ADMIN"]}><AddressesPage /></RoleRoute>} />
            <Route path="/cart" element={<><Seo title="Giỏ hàng" description="Xem sản phẩm và số lượng trong giỏ hàng." path="/cart" /><CartPage /></>} />
            <Route path="/checkout" element={<RoleRoute roles={["CUSTOMER", "STAFF", "ADMIN"]}><CheckoutPage /></RoleRoute>} />
            <Route path="/orders" element={<RoleRoute roles={["CUSTOMER", "STAFF", "ADMIN"]}><OrdersPage /></RoleRoute>} />
            <Route path="/orders/:id" element={<RoleRoute roles={["CUSTOMER", "STAFF", "ADMIN"]}><OrderDetailPage /></RoleRoute>} />
            <Route path="/payment-result" element={<><Seo title="Kết quả thanh toán" description="Xem kết quả thanh toán đơn hàng 22Tech." path="/payment-result" /><PaymentResultPage /></>} />
            <Route path="/simulated-vnpay" element={<RoleRoute roles={["CUSTOMER"]}><SimulatedPaymentPage /></RoleRoute>} />

            <Route path="/staff" element={<RoleRoute roles={["STAFF", "ADMIN"]}><StaffHome /></RoleRoute>} />
            <Route path="/staff/orders" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/orders"]}><StaffOrdersPage /></RoleRoute>} />
            <Route path="/staff/orders/:id" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/orders/:id"]}><StaffOrderDetailPage /></RoleRoute>} />
            <Route path="/staff/counter-sale" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/counter-sale"]}><CounterSalePage /></RoleRoute>} />
            <Route path="/staff/inventory" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/inventory"]}><InventoryPage /></RoleRoute>} />
            <Route path="/staff/receipts" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/receipts"]}><ReceiptsPage /></RoleRoute>} />
            <Route path="/staff/receipts/new" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/receipts/new"]}><NewReceiptPage /></RoleRoute>} />
            <Route path="/staff/receipts/:id" element={<RoleRoute roles={["STAFF", "ADMIN"]} permission={routePermissions["/staff/receipts/:id"]}><ReceiptDetailPage /></RoleRoute>} />

            <Route path="/500" element={<ServerErrorPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>

          <Route path="/admin" element={<RoleRoute roles={["ADMIN", "STAFF"]}><AdminLayout /></RoleRoute>}>
            <Route element={<RouteContent />}>
              <Route index element={<RoleRoute roles={["ADMIN"]}><AdminHome /></RoleRoute>} />
              <Route path="products" element={<RoleRoute roles={["ADMIN"]}><AdminProductsPage /></RoleRoute>} />
              <Route path="categories" element={<RoleRoute roles={["ADMIN"]}><AdminCategoriesPage /></RoleRoute>} />
              <Route path="inventory/adjustments" element={<RoleRoute roles={["ADMIN"]} permission={routePermissions["/admin/inventory/adjustments"]}><AdminAdjustmentsPage /></RoleRoute>} />
              <Route path="shipping-rules" element={<RoleRoute roles={["ADMIN"]}><ShippingRulesPage /></RoleRoute>} />
              <Route path="roles" element={<RoleRoute roles={["ADMIN"]}><StaffRolesPage /></RoleRoute>} />
              <Route path="users" element={<RoleRoute roles={["ADMIN"]}><AdminUsersPage /></RoleRoute>} />
              <Route path="reports" element={<RoleRoute roles={["ADMIN"]} permission={routePermissions["/admin/reports"]}><ReportsPage /></RoleRoute>} />
              <Route path="payments/review" element={<RoleRoute roles={["ADMIN"]} permission={routePermissions["/admin/payments/review"]}><AdminPaymentReviewsPage /></RoleRoute>} />
              <Route path="audit-events" element={<RoleRoute roles={["ADMIN"]}><AdminAuditLogsPage /></RoleRoute>} />
              <Route path="error-logs" element={<RoleRoute roles={["ADMIN"]}><AdminErrorLogsPage /></RoleRoute>} />
            </Route>
          </Route>
        </Routes>
      </main>
      <ChatWidget />
    </>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
