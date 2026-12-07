import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Coins,
  FileText,
  Shield,
  SlidersHorizontal,
  Tag,
  TrendingUp,
  Users,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useAdminErrorLogsQuery,
  useAdminPaymentReviewsQuery,
  useAdminProductsQuery,
  useAdminRevenueQuery,
  useAdminUsersQuery,
} from "../api/admin";
import { useStaffLowStockQuery } from "../api/staff";
import { Alert, StatTile, SectionHeader, PageHeader } from "../components";
import { formatVnd } from "../lib/formatters";

export function AdminHome() {
  const { token } = useAuth();
  const { data: products } = useAdminProductsQuery({ page_size: 1 });
  const { data: users } = useAdminUsersQuery({ page_size: 1 });
  const { data: revenue } = useAdminRevenueQuery();
  const { data: reviews } = useAdminPaymentReviewsQuery(1, 1);
  const { data: lowStock } = useStaffLowStockQuery(1, 1);
  const { data: errorLogs } = useAdminErrorLogsQuery({ level: "ERROR", page: "1", page_size: "1" });

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  const reviewCount = reviews?.total ?? 0;
  const lowStockCount = lowStock?.total ?? 0;
  const errorCount = errorLogs?.total ?? 0;

  return (
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader title="Quản trị" crumbs={[{ label: "Admin" }, { label: "Tổng quan" }]} />

      <div className="grid-3" style={{ marginBottom: "var(--sp-4)" }}>
        <StatTile
          label="Sản phẩm"
          value={products?.total ?? "—"}
          tone="accent"
          icon={<Tag size={22} />}
          to="/admin/products"
        />
        <StatTile
          label="Người dùng"
          value={users?.total ?? "—"}
          tone="neutral"
          icon={<Users size={22} />}
          to="/admin/users"
        />
        <StatTile
          label="Doanh thu lũy kế"
          value={revenue ? formatVnd(revenue.total_revenue_vnd) : "—"}
          tone="ok"
          icon={<Coins size={22} />}
          to="/admin/reports"
        />
      </div>

      <SectionHeader title="Cảnh báo vận hành" />
      <div className="grid-3" style={{ marginBottom: "var(--sp-5)" }}>
        <StatTile
          label="Thanh toán cần kiểm tra"
          value={reviews ? reviewCount : "—"}
          tone={reviewCount > 0 ? "warn" : "ok"}
          icon={<Shield size={22} />}
          to="/admin/payments/review"
        />
        <StatTile
          label="Biến thể tồn kho thấp"
          value={lowStock ? lowStockCount : "—"}
          tone={lowStockCount > 0 ? "warn" : "ok"}
          icon={<SlidersHorizontal size={22} />}
          to="/staff/inventory"
        />
        <StatTile
          label="Bản ghi lỗi (ERROR)"
          value={errorLogs ? errorCount : "—"}
          tone={errorCount > 0 ? "danger" : "neutral"}
          icon={<AlertTriangle size={22} />}
          to="/admin/error-logs"
        />
      </div>

      <SectionHeader title="Hành động nhanh" />
      <div className="grid-3">
        <Link to="/admin/products" className="stat-tile stat-tile-accent">
          <div className="stat-tile-icon">
            <Tag size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Quản lý SP</div>
            <div className="stat-tile-label">Thêm / sửa / biến thể / ảnh</div>
          </div>
        </Link>
        <Link to="/admin/users" className="stat-tile stat-tile-neutral">
          <div className="stat-tile-icon">
            <Users size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Người dùng</div>
            <div className="stat-tile-label">Tạo / sửa / khóa tài khoản</div>
          </div>
        </Link>
        <Link to="/admin/reports" className="stat-tile stat-tile-ok">
          <div className="stat-tile-icon">
            <TrendingUp size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Báo cáo</div>
            <div className="stat-tile-label">Doanh thu, top SP &amp; xuất Excel</div>
          </div>
        </Link>
        <Link to="/admin/payments/review" className="stat-tile stat-tile-warn">
          <div className="stat-tile-icon">
            <Shield size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Đối soát GD</div>
            <div className="stat-tile-label">Xử lý thanh toán trễ / lỗi</div>
          </div>
        </Link>
        <Link to="/admin/inventory/adjustments" className="stat-tile stat-tile-neutral">
          <div className="stat-tile-icon">
            <SlidersHorizontal size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Điều chỉnh kho</div>
            <div className="stat-tile-label">Kiểm kê &amp; đối soát tồn giữ</div>
          </div>
        </Link>
        <Link to="/admin/audit-events" className="stat-tile stat-tile-neutral">
          <div className="stat-tile-icon">
            <FileText size={20} />
          </div>
          <div>
            <div className="stat-tile-value">Nhật ký thao tác</div>
            <div className="stat-tile-label">Theo dõi thay đổi hệ thống</div>
          </div>
        </Link>
      </div>
    </div>
  );
}
