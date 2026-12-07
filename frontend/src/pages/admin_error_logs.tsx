import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useAdminErrorLogsQuery } from "../api/admin";
import { AdminPagination, useAdminListFilters } from "../components/admin/AdminListControls";
import { Alert, Button, Card, Chip, PageHeader } from "../components";
import { EmptyState, Spinner } from "./shared";

export function AdminErrorLogsPage() {
  const { token } = useAuth();
  const { params, page, setFilters, setPage } = useAdminListFilters();
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const pageSize = 20;

  const level = params.level ?? "";
  const errorCode = params.error_code ?? "";

  const { data, isLoading, error, refetch } = useAdminErrorLogsQuery({
    level: level || undefined,
    error_code: errorCode.trim() || undefined,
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
        title="Nhật ký lỗi hệ thống"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Nhật ký lỗi" }]}
        subtitle={`Tổng cộng ${total} bản ghi từ cơ sở dữ liệu`}
        action={
          <Button variant="secondary" onClick={() => void refetch()}>
            <RefreshCw size={14} /> Làm mới
          </Button>
        }
      />

      <Card style={{ marginBottom: "1rem" }}>
        <div className="toolbar-filters">
          <select
            aria-label="Mức độ lỗi"
            value={level}
            onChange={(e) => setFilters({ level: e.target.value || undefined })}
          >
            <option value="">Tất cả mức độ</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>

          <input
            aria-label="Mã lỗi"
            placeholder="Lọc theo mã lỗi (VD: VALIDATION_ERROR)..."
            value={errorCode}
            onChange={(e) => setFilters({ error_code: e.target.value || undefined })}
            style={{ flex: 1, minWidth: 220 }}
          />

          {(level || errorCode) && (
            <Button
              variant="ghost"
              onClick={() => setFilters({ level: undefined, error_code: undefined })}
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
          text="Không có nhật ký lỗi nào khớp bộ lọc."
          icon={<AlertTriangle size={36} />}
        />
      ) : (
        <Card>
          <div style={{ overflowX: "auto" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Thời gian</th>
                  <th>Mức độ</th>
                  <th>Mã lỗi</th>
                  <th>Endpoint</th>
                  <th>Thông điệp</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {items.map((log) => {
                  const isOpen = expandedId === log.id;
                  return (
                    <Fragment key={log.id}>
                      <tr>
                        <td className="muted" style={{ whiteSpace: "nowrap", fontSize: "0.82rem" }}>
                          {new Date(log.created_at).toLocaleString("vi-VN")}
                        </td>
                        <td>
                          <Chip tone={log.level === "ERROR" || log.level === "CRITICAL" ? "danger" : "warn"}>
                            {log.level}
                          </Chip>
                        </td>
                        <td>
                          <code>{log.error_code ?? "—"}</code>
                          {log.status_code ? (
                            <span className="muted" style={{ marginLeft: 6, fontSize: "0.8rem" }}>
                              ({log.status_code})
                            </span>
                          ) : null}
                        </td>
                        <td style={{ fontSize: "0.85rem" }}>
                          {log.http_method ? <strong>{log.http_method} </strong> : null}
                          <span>{log.request_path ?? log.logger_name}</span>
                        </td>
                        <td style={{ maxWidth: 340, fontSize: "0.88rem" }}>{log.message}</td>
                        <td>
                          {(log.traceback || log.details_json) && (
                            <Button
                              variant="ghost"
                              style={{ padding: "0.25rem 0.5rem", fontSize: "0.8rem" }}
                              onClick={() => setExpandedId(isOpen ? null : log.id)}
                            >
                              {isOpen ? "Ẩn" : "Chi tiết"}
                            </Button>
                          )}
                        </td>
                      </tr>
                      {isOpen && (
                        <tr>
                          <td colSpan={6} style={{ background: "var(--surface-2, rgba(0,0,0,0.03))" }}>
                            {log.details_json && (
                              <pre style={{ margin: "0 0 0.5rem", fontSize: "0.78rem", overflowX: "auto" }}>
                                {log.details_json}
                              </pre>
                            )}
                            {log.traceback && (
                              <pre style={{ margin: 0, fontSize: "0.78rem", overflowX: "auto", color: "var(--danger)" }}>
                                {log.traceback}
                              </pre>
                            )}
                          </td>
                        </tr>
                      )}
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
