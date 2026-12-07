import { hasPermission } from "../lib/permissions";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Package,
  Coins,
  AlertTriangle,
  Inbox,
  Tag,
  Search,
  ChevronRight,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useStaffInventoryQuery,
  useStaffLowStockQuery,
  useStaffOrdersQuery,
  useStaffProductsQuery,
} from "../api/staff";
import {
  Button,
  Alert,
  Chip,
  StatTile,
  SectionHeader,
  PageHeader,
} from "../components";
import { formatVnd, fulfillmentLabel, orderSourceLabel, orderStatusLabel } from "../lib/formatters";
import { Spinner, EmptyState } from "./shared";
import { StaffLayout } from "./staff_layout";
import { useFeatures } from "../api/features";
import { COUNTER_DISABLED_MESSAGE, DisabledFeature } from "../disabledFeature";

export function StaffHome() {
  const { token, user } = useAuth();
  const { data: features } = useFeatures();
  const { data: orders, isLoading: lOrders } = useStaffOrdersQuery({});
  const { data: lowStock, isLoading: lLowStock } = useStaffLowStockQuery();
  const { isLoading: lInv } = useStaffInventoryQuery();
  const { data: products, isLoading: lProds } = useStaffProductsQuery();

  const orderItems = orders?.items ?? [];
  const pendingCount = orderItems.filter(
    (o) => o.status === "PENDING_FULFILLMENT" || o.status === "PENDING_PAYMENT",
  ).length;
  const lowStockCount = lowStock?.total ?? lowStock?.items?.length ?? 0;
  const productCount = products?.total ?? products?.items?.length ?? 0;
  const counterTile = <>
    <div className="stat-tile-icon"><Coins size={20} /></div>
    <div>
      <div className="stat-tile-value">Bán tại quầy</div>
      {features?.counter_sale && <div className="stat-tile-label">Tạo đơn nhanh</div>}
    </div>
  </>;

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  return (
    <StaffLayout activePath="/staff">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader title="Tổng quan" crumbs={[{ label: "Staff" }, { label: "Tổng quan" }]} />
        {lOrders || lInv ? <Spinner /> : null}

        <div className="grid-4" style={{ marginBottom: "var(--sp-5)" }}>
          <StatTile
            label="Đơn chờ xử lý"
            value={lOrders ? "—" : pendingCount}
            tone="warn"
            icon={<Package size={22} />}
            to="/staff/orders"
          />
          {hasPermission(user, "inventory.view") && <StatTile
            label="Tồn kho thấp"
            value={lLowStock ? "—" : lowStockCount}
            tone={!lLowStock && lowStockCount > 0 ? "danger" : "ok"}
            icon={<AlertTriangle size={22} />}
            to="/staff/inventory"
          />}
          <StatTile
            label="Tổng đơn hàng"
            value={lOrders ? "—" : orderItems.length}
            tone="accent"
            icon={<Coins size={22} />}
            to="/staff/orders"
          />
          <StatTile
            label="Tổng sản phẩm"
            value={lProds ? "—" : productCount}
            tone="neutral"
            icon={<Tag size={22} />}
          />
        </div>

        <SectionHeader
          title="Hành động nhanh"
          action={
            <Link to="/staff/orders" style={{ fontSize: "0.85rem" }}>
              Xem tất cả <ChevronRight size={14} />
            </Link>
          }
        />
        <div className="grid-3">
          <Link to="/staff/orders" className="stat-tile stat-tile-accent">
            <div className="stat-tile-icon">
              <Package size={20} />
            </div>
            <div>
              <div className="stat-tile-value">Xử lý đơn</div>
              <div className="stat-tile-label">Bán online / tại quầy</div>
            </div>
          </Link>
          {hasPermission(user, "orders.counter_sale") && (features?.counter_sale
            ? <Link to="/staff/counter-sale" className="stat-tile stat-tile-ok">{counterTile}</Link>
            : <DisabledFeature className="stat-tile" title={COUNTER_DISABLED_MESSAGE} note="Chưa hỗ trợ">{counterTile}</DisabledFeature>
          )}
          {hasPermission(user, "inventory.receipts") && <Link to="/staff/receipts" className="stat-tile stat-tile-warn">
            <div className="stat-tile-icon">
              <Inbox size={20} />
            </div>
            <div>
              <div className="stat-tile-value">Nhập kho</div>
              <div className="stat-tile-label">Phiếu nhập mới</div>
            </div>
          </Link>}
        </div>
      </div>
    </StaffLayout>
  );
}

export function StaffOrdersPage() {
  const { token } = useAuth();
  const [status, setStatus] = useState("");
  const [source, setSource] = useState("");
  const [fulfillment, setFulfillment] = useState("");
  const [codeQuery, setCodeQuery] = useState("");

  const { data, isLoading, refetch } = useStaffOrdersQuery({
    status: status || undefined,
    source: source || undefined,
    fulfillment: fulfillment || undefined,
  });

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  const statuses = [
    { key: "", label: "Tất cả" },
    { key: "PENDING_PAYMENT", label: "Chờ TT" },
    { key: "PENDING_FULFILLMENT", label: "Chờ xử lý" },
    { key: "IN_DELIVERY", label: "Đang giao" },
    { key: "READY_FOR_PICKUP", label: "Sẵn sàng" },
    { key: "COMPLETED", label: "Hoàn tất" },
    { key: "CANCELLED", label: "Đã hủy" },
  ];

  const items = (data?.items ?? []).filter((o) =>
    !codeQuery.trim() || o.order_code.toLowerCase().includes(codeQuery.trim().toLowerCase()),
  );

  return (
    <StaffLayout activePath="/staff/orders">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title="Đơn hàng"
          crumbs={[{ label: "Staff", to: "/staff" }, { label: "Đơn hàng" }]}
          subtitle={`${items.length} đơn`}
        />

        <div className="chip-filter" style={{ marginBottom: "0.75rem" }}>
          {statuses.map((s) => (
            <button
              key={s.key}
              className={status === s.key ? "active" : ""}
              onClick={() => setStatus(s.key)}
            >
              {s.label}
            </button>
          ))}
        </div>

        <div className="toolbar-filters" style={{ marginBottom: "var(--sp-4)" }}>
          <input
            aria-label="Tìm mã đơn hàng"
            placeholder="Tìm theo mã đơn (VD: OD-)…"
            value={codeQuery}
            onChange={(e) => setCodeQuery(e.target.value)}
          />
          <select
            aria-label="Nguồn đơn hàng"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="">Nguồn: tất cả</option>
            <option value="ONLINE">Online</option>
            <option value="COUNTER">Tại quầy</option>
          </select>
          <select
            aria-label="Hình thức nhận đơn"
            value={fulfillment}
            onChange={(e) => setFulfillment(e.target.value)}
          >
            <option value="">Hình thức: tất cả</option>
            <option value="DELIVERY">Giao tận nơi</option>
            <option value="PICKUP">Nhận tại quầy</option>
          </select>
          <Button variant="secondary" onClick={() => void refetch()} style={{ fontSize: "0.85rem" }}>
            <Search size={14} /> Làm mới
          </Button>
        </div>

        {isLoading ? <Spinner /> : null}
        {items.length === 0 && !isLoading ? <EmptyState text="Không có đơn hàng." /> : null}

        {items.length > 0 ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Mã</th>
                  <th>Ngày tạo</th>
                  <th>Nguồn</th>
                  <th>Nhận hàng</th>
                  <th>Trạng thái</th>
                  <th>Tổng</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((o) => (
                  <tr key={o.id}>
                    <td>
                      <Link to={`/staff/orders/${o.id}`} style={{ fontFamily: "monospace", fontWeight: 600 }}>
                        {o.order_code}
                      </Link>
                    </td>
                    <td className="muted" style={{ fontSize: "0.82rem", whiteSpace: "nowrap" }}>
                      {new Date(o.created_at).toLocaleString("vi-VN")}
                    </td>
                    <td>
                      <Chip tone={o.source === "ONLINE" ? "accent" : "ok"}>{orderSourceLabel(o.source)}</Chip>
                    </td>
                    <td className="muted" style={{ fontSize: "0.85rem" }}>
                      {fulfillmentLabel(o.fulfillment)}
                    </td>
                    <td>
                      <span className={`badge-status ${o.status}`}>{orderStatusLabel(o.status)}</span>
                    </td>
                    <td>{formatVnd(o.total_amount_vnd)}</td>
                    <td style={{ textAlign: "right" }}>
                      <Link to={`/staff/orders/${o.id}`} style={{ fontSize: "0.85rem" }}>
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
    </StaffLayout>
  );
}
