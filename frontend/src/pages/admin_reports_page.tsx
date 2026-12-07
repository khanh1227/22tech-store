import { useState } from "react";
import { Link } from "react-router-dom";
import { Package, Coins, Download, TrendingUp, ArrowUpDown, ArrowUp, ArrowDown } from "lucide-react";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";
import {
  useAdminInventoryReportQuery,
  useAdminRevenueQuery,
  useAdminTopProductsQuery,
} from "../api/admin";
import { AdminPagination } from "../components/admin/AdminListControls";
import {
  Card,
  Alert,
  Button,
  Chip,
  FormField,
  StatTile,
  SectionHeader,
  PageHeader,
} from "../components";
import { useToast } from "../lib/toast";
import { formatVnd } from "../lib/formatters";
import { Spinner, EmptyState } from "./shared";

function toLocalIsoDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

type PeriodPreset = "today" | "7d" | "30d" | "all" | "custom";

export function ReportsPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const [period, setPeriod] = useState<PeriodPreset>("30d");
  const [baseDate] = useState(() => new Date());
  const [customFrom, setCustomFrom] = useState("");
  const [customTo, setCustomTo] = useState("");
  const [source, setSource] = useState<"" | "ONLINE" | "COUNTER">("");
  const [topSort, setTopSort] = useState<"qty" | "revenue">("qty");
  const [invPage, setInvPage] = useState(1);
  const [invSortKey, setInvSortKey] = useState<"on_hand_qty" | "held_qty" | "available_qty" | null>(null);
  const [invSortDir, setInvSortDir] = useState<"asc" | "desc">("desc");
  const [exporting, setExporting] = useState<string | null>(null);

  const dateRange = (() => {
    if (period === "custom") {
      return { from: customFrom || undefined, to: customTo || undefined };
    }
    if (period === "today") {
      const today = toLocalIsoDate(baseDate);
      return { from: today, to: today };
    }
    if (period === "7d") {
      const d = new Date(baseDate);
      d.setDate(d.getDate() - 7);
      return { from: toLocalIsoDate(d), to: undefined };
    }
    if (period === "30d") {
      const d = new Date(baseDate);
      d.setDate(d.getDate() - 30);
      return { from: toLocalIsoDate(d), to: undefined };
    }
    return { from: undefined, to: undefined };
  })();

  const sourceParam = source || undefined;
  const { data: revenue, isLoading: lRev, error: revError } = useAdminRevenueQuery(
    dateRange.from,
    dateRange.to,
    sourceParam,
  );
  const { data: topProducts, isLoading: lTop } = useAdminTopProductsQuery({
    from: dateRange.from,
    to: dateRange.to,
    source: sourceParam,
    sort_by: topSort,
    limit: 10,
  });
  const { data: invReport, isLoading: lInv } = useAdminInventoryReportQuery(
    invPage,
    10,
    invSortKey ?? undefined,
    invSortDir,
  );

  async function handleExport(kind: "revenue" | "top", fmt: "csv" | "xlsx") {
    if (!token) return;
    const key = `${kind}-${fmt}`;
    setExporting(key);
    try {
      if (kind === "revenue") {
        const blob = await api.adminExportRevenue(
          token,
          fmt,
          dateRange.from,
          dateRange.to,
          sourceParam,
        );
        downloadBlob(blob, `revenue-report.${fmt}`);
      } else {
        const blob = await api.adminExportTopProducts(token, fmt, {
          from: dateRange.from,
          to: dateRange.to,
          source: sourceParam,
          sort_by: topSort,
          limit: 50,
        });
        downloadBlob(blob, `top-products.${fmt}`);
      }
      push("success", `Đã tải báo cáo ${fmt.toUpperCase()}.`);
    } catch (e) {
      push("error", (e as Error).message);
    } finally {
      setExporting(null);
    }
  }

  function toggleInvSort(key: "on_hand_qty" | "held_qty" | "available_qty") {
    setInvPage(1);
    if (invSortKey !== key) {
      setInvSortKey(key);
      setInvSortDir("desc");
    } else if (invSortDir === "desc") {
      setInvSortDir("asc");
    } else {
      setInvSortKey(null);
    }
  }

  function renderSortIcon(key: "on_hand_qty" | "held_qty" | "available_qty") {
    if (invSortKey !== key) return <ArrowUpDown size={13} style={{ opacity: 0.45 }} />;
    return invSortDir === "asc" ? <ArrowUp size={13} /> : <ArrowDown size={13} />;
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  const series = revenue?.series ?? [];
  const maxRev = Math.max(...series.map((s) => s.revenue_vnd), 1);
  const bySource = revenue?.by_source ?? {};
  const donutColors: Record<string, string> = { ONLINE: "#2563eb", COUNTER: "#16a34a" };
  const channels = Object.entries(bySource).filter(([, count]) => count > 0);
  const totalSource = channels.reduce((sum, [, count]) => sum + count, 0);
  let offset = 0;
  const donutSegments = channels.map(([channel, count]) => {
    const length = (100 * count) / totalSource;
    const segment = { channel, length, offset, color: donutColors[channel] ?? "#94a3b8" };
    offset += length;
    return segment;
  });

  const periodLabel =
    period === "all"
      ? "tất cả"
      : period === "today"
        ? "hôm nay"
        : period === "7d"
          ? "7 ngày"
          : period === "30d"
            ? "30 ngày"
            : `${dateRange.from ?? "đầu"} → ${dateRange.to ?? "nay"}`;

  return (
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader
        title="Báo cáo"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Báo cáo" }]}
        action={
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
            <Button
              variant="secondary"
              disabled={exporting !== null}
              onClick={() => void handleExport("revenue", "csv")}
            >
              <Download size={14} /> {exporting === "revenue-csv" ? "Đang xuất…" : "CSV"}
            </Button>
            <Button
              variant="secondary"
              disabled={exporting !== null}
              onClick={() => void handleExport("revenue", "xlsx")}
            >
              <Download size={14} /> {exporting === "revenue-xlsx" ? "Đang xuất…" : "Excel"}
            </Button>
          </div>
        }
      />

      <Card style={{ marginBottom: "var(--sp-4)" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", alignItems: "flex-end", justifyContent: "space-between" }}>
          <div className="chip-filter">
            {(["today", "7d", "30d", "all", "custom"] as const).map((p) => (
              <button key={p} type="button" className={period === p ? "active" : ""} onClick={() => setPeriod(p)}>
                {p === "today"
                  ? "Hôm nay"
                  : p === "7d"
                    ? "7 ngày"
                    : p === "30d"
                      ? "30 ngày"
                      : p === "all"
                        ? "Tất cả"
                        : "Tùy chọn"}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.65rem", alignItems: "flex-end" }}>
            {period === "custom" ? (
              <>
                <FormField label="Từ ngày">
                  <input type="date" value={customFrom} onChange={(e) => setCustomFrom(e.target.value)} />
                </FormField>
                <FormField label="Đến ngày">
                  <input type="date" value={customTo} onChange={(e) => setCustomTo(e.target.value)} />
                </FormField>
              </>
            ) : null}
            <FormField label="Kênh bán">
              <select value={source} onChange={(e) => setSource(e.target.value as "" | "ONLINE" | "COUNTER")}>
                <option value="">Tất cả kênh</option>
                <option value="ONLINE">Online</option>
                <option value="COUNTER">Tại quầy</option>
              </select>
            </FormField>
          </div>
        </div>
      </Card>

      {revError ? <Alert kind="error">{(revError as Error).message}</Alert> : null}

      <div className="grid-2" style={{ marginBottom: "var(--sp-5)" }}>
        <StatTile
          label="Doanh thu từ đơn hoàn tất đã thanh toán"
          value={revenue ? formatVnd(revenue.total_revenue_vnd) : "—"}
          tone="ok"
          icon={<Coins size={22} />}
        />
        <StatTile
          label="Số đơn hoàn tất"
          value={revenue?.completed_paid_orders ?? "—"}
          tone="accent"
          icon={<Package size={22} />}
        />
      </div>

      <div className="reports-charts-grid" style={{ marginBottom: "var(--sp-5)" }}>
        <Card>
          <SectionHeader title={`Doanh thu theo ngày (${periodLabel})`} />
          {lRev ? <Spinner /> : null}
          {series.length === 0 ? (
            <EmptyState text="Chưa có dữ liệu doanh thu." />
          ) : (
            <div className="bar-chart-scroll">
              <div className="bar-chart">
                {series.map((s) => (
                  <div
                    key={s.date}
                    className="bar"
                    style={{ height: `${Math.round((s.revenue_vnd / maxRev) * 100)}%` }}
                    title={`${s.date}: ${formatVnd(s.revenue_vnd)}`}
                  >
                    <span className="bar-value">
                      {s.revenue_vnd > 0 ? formatVnd(s.revenue_vnd) : ""}
                    </span>
                    <span className="bar-label">{s.date.slice(5)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>

        <Card>
          <SectionHeader title="Cơ cấu kênh bán hàng (Online vs Tại quầy)" />
          {totalSource === 0 ? (
            <EmptyState text="Chưa có đơn hoàn tất trong giai đoạn này." />
          ) : (
            <div className="donut-wrap">
              <svg width="120" height="120" viewBox="0 0 120 120" aria-hidden="true">
                <circle cx="60" cy="60" r="50" fill="none" stroke="var(--bg)" strokeWidth="18" />
                {donutSegments.map((seg) => (
                  <circle
                    key={seg.channel}
                    cx="60"
                    cy="60"
                    r="50"
                    pathLength="100"
                    fill="none"
                    stroke={seg.color}
                    strokeWidth="18"
                    strokeDasharray={`${seg.length} 100`}
                    strokeDashoffset={-seg.offset}
                    transform="rotate(-90 60 60)"
                  />
                ))}
              </svg>
              <div className="donut-legend">
                {channels.map(([k, v]) => (
                  <div key={k} className="dl-row">
                    <span
                      className="dl-swatch"
                      style={{ background: donutColors[k] ?? "#94a3b8" }}
                    />
                    <span style={{ width: 110 }}>
                      {k === "ONLINE" ? "Online" : "Tại quầy"}
                    </span>
                    <strong>{v} đơn</strong>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>

      <Card style={{ marginBottom: "var(--sp-5)" }}>
        <SectionHeader
          title="Top sản phẩm bán chạy"
          action={
            <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", alignItems: "center" }}>
              <div className="chip-filter">
                <button type="button" className={topSort === "qty" ? "active" : ""} onClick={() => setTopSort("qty")}>
                  Theo số lượng
                </button>
                <button type="button" className={topSort === "revenue" ? "active" : ""} onClick={() => setTopSort("revenue")}>
                  Theo doanh thu
                </button>
              </div>
              <Button
                variant="ghost"
                style={{ fontSize: "0.8rem" }}
                disabled={exporting !== null}
                onClick={() => void handleExport("top", "csv")}
              >
                <Download size={13} /> CSV
              </Button>
              <Button
                variant="ghost"
                style={{ fontSize: "0.8rem" }}
                disabled={exporting !== null}
                onClick={() => void handleExport("top", "xlsx")}
              >
                <Download size={13} /> Excel
              </Button>
            </div>
          }
        />
        {lTop ? <Spinner /> : null}
        {(topProducts?.items ?? []).length === 0 && !lTop ? (
          <EmptyState text="Chưa có dữ liệu sản phẩm bán ra trong giai đoạn này." icon={<TrendingUp size={28} />} />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>SKU</th>
                  <th>Sản phẩm / Biến thể</th>
                  <th style={{ textAlign: "right" }}>Số lượng bán</th>
                  <th style={{ textAlign: "right" }}>Doanh thu</th>
                </tr>
              </thead>
              <tbody>
                {(topProducts?.items ?? []).map((item, index) => (
                  <tr key={item.variant_id}>
                    <td>{index + 1}</td>
                    <td><code>{item.sku}</code></td>
                    <td>
                      <strong>{item.product_name}</strong>
                      <div className="muted" style={{ fontSize: "0.8rem" }}>{item.variant_name}</div>
                    </td>
                    <td style={{ textAlign: "right", fontWeight: 600 }}>{item.qty_sold}</td>
                    <td style={{ textAlign: "right", fontWeight: 700 }}>{formatVnd(item.revenue_vnd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <SectionHeader
          title="Báo cáo tồn kho hiện tại"
          action={<Link to="/admin/inventory/adjustments" className="btn btn-secondary">Điều chỉnh kho</Link>}
        />
        {lInv ? <Spinner /> : null}
        {(invReport?.items ?? []).length === 0 && !lInv ? (
          <EmptyState text="Chưa có dữ liệu tồn kho." />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>SKU</th>
                    <th>Sản phẩm / Biến thể</th>
                    <th style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        onClick={() => toggleInvSort("on_hand_qty")}
                        style={{ background: "none", border: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.25rem" }}
                      >
                        Thực tế {renderSortIcon("on_hand_qty")}
                      </button>
                    </th>
                    <th style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        onClick={() => toggleInvSort("held_qty")}
                        style={{ background: "none", border: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.25rem" }}
                      >
                        Đang giữ {renderSortIcon("held_qty")}
                      </button>
                    </th>
                    <th style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        onClick={() => toggleInvSort("available_qty")}
                        style={{ background: "none", border: "none", padding: 0, font: "inherit", color: "inherit", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.25rem" }}
                      >
                        Khả dụng {renderSortIcon("available_qty")}
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {(invReport?.items ?? []).map((inv) => {
                    const isOos = inv.available_qty <= 0;
                    const isLow = !isOos && inv.available_qty <= 5;
                    return (
                      <tr key={inv.variant_id}>
                        <td><code>{inv.sku}</code></td>
                        <td>
                          <strong>{inv.product_name}</strong>
                          <div className="muted" style={{ fontSize: "0.8rem" }}>{inv.variant_name}</div>
                        </td>
                        <td style={{ textAlign: "right" }}>{inv.on_hand_qty}</td>
                        <td style={{ textAlign: "right" }}>{inv.held_qty}</td>
                        <td style={{ textAlign: "right" }}>
                          <Chip tone={isOos ? "danger" : isLow ? "warn" : "ok"}>
                            {inv.available_qty}
                          </Chip>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <AdminPagination
              page={invPage}
              pageSize={10}
              total={invReport?.total}
              onPageChange={setInvPage}
            />
          </>
        )}
      </Card>
    </div>
  );
}
