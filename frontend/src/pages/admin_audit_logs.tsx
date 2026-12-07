import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, RefreshCw } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useAdminAuditEventsQuery } from "../api/admin";
import { AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { Alert, Button, Card, Chip, PageHeader } from "../components";
import { EmptyState, Spinner } from "./shared";

const COMMON_AUDIT_ACTIONS = [
  "USER_CREATE",
  "USER_UPDATE",
  "USER_LOCK",
  "USER_UNLOCK",
  "PRODUCT_UPDATE",
  "PRODUCT_DELETE",
  "VARIANT_UPDATE",
  "VARIANT_DELETE",
  "STOCK_ADJUST",
  "INVENTORY_RECONCILE",
  "PAYMENT_REVIEW_RESOLVE",
  "SHIPPING_RULE_CREATE",
  "SHIPPING_RULE_UPDATE",
  "SHIPPING_RULE_DELETE",
];

export function AdminAuditLogsPage() {
  const { token } = useAuth();
  const { params, page, setFilters, setPage } = useAdminListFilters();
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const pageSize = 20;

  const entityType = params.entity_type ?? "";
  const action = params.action ?? "";
  const actorId = params.actor_user_id ?? "";
  const fromDate = params.from_date ?? "";
  const toDate = params.to_date ?? "";

  const { data, isLoading, error, refetch } = useAdminAuditEventsQuery({
    entity_type: entityType.trim() || undefined,
    action: action.trim() || undefined,
    actor_user_id: actorId.trim() || undefined,
    from_date: fromDate || undefined,
    to_date: toDate || undefined,
    page: String(page),
    page_size: String(pageSize),
  });

  if (!token) {
    return (
      <div className="page">
        <Alert kind="info">
          Vui lòng <Link to="/login">đăng nhập</Link>.
        </Alert>
      </div>
    );
  }

  const items = data?.items ?? [];
  const total = data?.total ?? 0;

  return (
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader
        title="Nhật ký thao tác"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Nhật ký thao tác" }]}
        subtitle={`Tổng cộng ${total} sự kiện nghiệp vụ`}
        action={
          <Button variant="secondary" onClick={() => void refetch()}>
            <RefreshCw size={14} /> Làm mới
          </Button>
        }
      />

      <Card style={{ marginBottom: "1rem" }}>
        <div className="toolbar-filters">
          <select
            aria-label="Loại đối tượng"
            value={entityType}
            onChange={(e) => setFilters({ entity_type: e.target.value || undefined })}
          >
            <option value="">Tất cả đối tượng</option>
            <option value="User">User</option>
            <option value="Category">Category</option>
            <option value="Product">Product</option>
            <option value="ProductVariant">ProductVariant</option>
            <option value="Order">Order</option>
            <option value="Payment">Payment</option>
            <option value="StockReceipt">StockReceipt</option>
            <option value="Inventory">Inventory</option>
            <option value="ShippingRule">ShippingRule</option>
          </select>

          <input
            aria-label="Hành động"
            list="audit-action-suggestions"
            placeholder="Hành động (VD: USER_LOCK, VARIANT_UPDATE)…"
            value={action}
            onChange={(e) => setFilters({ action: e.target.value || undefined })}
            style={{ flex: 1, minWidth: 180 }}
          />
          <datalist id="audit-action-suggestions">
            {COMMON_AUDIT_ACTIONS.map((act) => (
              <option key={act} value={act} />
            ))}
          </datalist>

          <input
            aria-label="ID người thao tác"
            placeholder="Actor User ID…"
            value={actorId}
            onChange={(e) => setFilters({ actor_user_id: e.target.value || undefined })}
            style={{ minWidth: 180 }}
          />

          <input
            aria-label="Từ ngày"
            type="date"
            value={fromDate}
            onChange={(e) => setFilters({ from_date: e.target.value || undefined })}
          />

          <input
            aria-label="Đến ngày"
            type="date"
            value={toDate}
            onChange={(e) => setFilters({ to_date: e.target.value || undefined })}
          />

          {(entityType || action || actorId || fromDate || toDate) && (
            <Button
              variant="ghost"
              onClick={() =>
                setFilters({
                  entity_type: undefined,
                  action: undefined,
                  actor_user_id: undefined,
                  from_date: undefined,
                  to_date: undefined,
                })
              }
            >
              Xóa lọc
            </Button>
          )}
        </div>
      </Card>

      {error ? <Alert kind="error">{(error as Error).message}</Alert> : null}

      {isLoading ? (
        <Spinner />
      ) : items.length === 0 ? (
        <EmptyState
          text="Không có nhật ký thao tác nào khớp bộ lọc."
          icon={<FileText size={32} />}
        />
      ) : (
        <Card>
          <div style={{ overflowX: "auto" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Thời gian</th>
                  <th>Actor</th>
                  <th>Hành động</th>
                  <th>Đối tượng</th>
                  <th>IP / Request</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((ev) => {
                  const isOpen = expandedId === ev.id;
                  return (
                    <Fragment key={ev.id}>
                      <tr>
                        <td className="muted" style={{ whiteSpace: "nowrap", fontSize: "0.82rem" }}>
                          {new Date(ev.created_at).toLocaleString("vi-VN")}
                        </td>
                        <td style={{ fontSize: "0.82rem" }}>
                          {ev.actor_role ? <Chip tone="neutral">{ev.actor_role}</Chip> : "—"}
                          <div className="muted" style={{ fontFamily: "monospace", fontSize: "0.75rem" }}>
                            {ev.actor_user_id ? ev.actor_user_id.slice(0, 8) : "system"}
                          </div>
                        </td>
                        <td>
                          <code>{ev.action}</code>
                        </td>
                        <td style={{ fontSize: "0.85rem" }}>
                          <strong>{ev.entity_type}</strong>
                          {ev.entity_id ? (
                            <span className="muted" style={{ marginLeft: 6, fontFamily: "monospace", fontSize: "0.78rem" }}>
                              {ev.entity_id.slice(0, 12)}
                            </span>
                          ) : null}
                        </td>
                        <td className="muted" style={{ fontSize: "0.78rem" }}>
                          {ev.ip ?? "—"}
                          {ev.request_id ? <div>rid: {ev.request_id.slice(0, 10)}</div> : null}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          {(ev.before_json || ev.after_json) ? (
                            <Button
                              variant="ghost"
                              style={{ padding: "0.25rem 0.5rem", fontSize: "0.8rem" }}
                              onClick={() => setExpandedId(isOpen ? null : ev.id)}
                            >
                              {isOpen ? "Ẩn" : "Chi tiết"}
                            </Button>
                          ) : null}
                        </td>
                      </tr>
                      {isOpen ? (
                        <tr>
                          <td colSpan={6} style={{ background: "var(--surface-2, rgba(0,0,0,0.03))" }}>
                            <div className="grid-2" style={{ gap: "0.75rem" }}>
                              <div>
                                <strong style={{ fontSize: "0.8rem" }}>Before</strong>
                                <pre style={{ margin: "0.25rem 0 0", fontSize: "0.76rem", overflowX: "auto" }}>
                                  {ev.before_json ?? "—"}
                                </pre>
                              </div>
                              <div>
                                <strong style={{ fontSize: "0.8rem" }}>After</strong>
                                <pre style={{ margin: "0.25rem 0 0", fontSize: "0.76rem", overflowX: "auto" }}>
                                  {ev.after_json ?? "—"}
                                </pre>
                              </div>
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          <AdminPagination page={page} pageSize={pageSize} total={total} onPageChange={setPage} />
        </Card>
      )}
    </div>
  );
}
