import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Filter,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useStaffInventoryQuery,
  useStaffLowStockQuery,
  useStaffStockMovementsQuery,
} from "../api/staff";
import { Alert, Button, Card, Chip, PageHeader, SectionHeader } from "../components";
import { stockMovementReasonLabel } from "../lib/formatters";
import { EmptyState, Spinner } from "./shared";
import { StaffLayout } from "./staff_layout";

type SortField = "name" | "sku" | "on_hand" | "held" | "available";
type SortDir = "asc" | "desc";

function SortableTh({
  label,
  field,
  activeField,
  dir,
  onToggle,
}: {
  label: string;
  field: SortField;
  activeField: SortField | null;
  dir: SortDir;
  onToggle: (f: SortField) => void;
}) {
  const isActive = activeField === field;
  const Icon = !isActive ? ArrowUpDown : dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th aria-sort={isActive ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      <div className="th-sort-wrap">
        <span>{label}</span>
        <button
          type="button"
          className={`th-sort-btn ${isActive ? "active" : ""}`}
          aria-label={`Sắp xếp theo ${label}`}
          title={
            isActive
              ? dir === "asc"
                ? "Đang xếp tăng dần — bấm để giảm dần"
                : "Đang xếp giảm dần — bấm để tăng dần"
              : `Sắp xếp theo ${label}`
          }
          onClick={() => onToggle(field)}
        >
          <Icon size={13} />
        </button>
      </div>
    </th>
  );
}

export function InventoryPage() {
  const { token } = useAuth();
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState("");
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [lowExpanded, setLowExpanded] = useState(true);
  const [sortField, setSortField] = useState<SortField | null>(null);
  const [sortDir, setSortDir] = useState<SortDir>("asc");

  const { data, isLoading } = useStaffInventoryQuery(1, 200);
  const { data: lowStockData } = useStaffLowStockQuery(1, 200);
  const { data: movementsData } = useStaffStockMovementsQuery();

  const rawItems = useMemo(() => data?.items ?? [], [data?.items]);
  const total = data?.total ?? rawItems.length;
  const lowStock = useMemo(() => lowStockData?.items ?? [], [lowStockData?.items]);
  const lowStockMap = useMemo(
    () => new Map(lowStock.map((i) => [i.variant_id, i])),
    [lowStock],
  );
  const variantMetaMap = useMemo(
    () =>
      new Map(
        rawItems.map((i) => [
          i.variant_id,
          `${i.product_name ?? ""} ${i.variant_name ?? ""}`.trim() || i.sku,
        ]),
      ),
    [rawItems],
  );
  const movements = movementsData?.items ?? [];

  const filteredItems = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return rawItems.filter((i) => {
      if (lowStockOnly && !lowStockMap.has(i.variant_id) && i.available_qty > 2) {
        return false;
      }
      if (!q) return true;
      return (
        (i.product_name ?? "").toLowerCase().includes(q) ||
        (i.variant_name ?? "").toLowerCase().includes(q) ||
        i.sku.toLowerCase().includes(q)
      );
    });
  }, [filter, lowStockMap, lowStockOnly, rawItems]);

  const sortedItems = useMemo(() => {
    if (!sortField) return filteredItems;
    const copy = [...filteredItems];
    const mult = sortDir === "asc" ? 1 : -1;
    copy.sort((a, b) => {
      switch (sortField) {
        case "name": {
          const na = `${a.product_name ?? ""} ${a.variant_name ?? ""}`.trim();
          const nb = `${b.product_name ?? ""} ${b.variant_name ?? ""}`.trim();
          return mult * na.localeCompare(nb, "vi");
        }
        case "sku":
          return mult * a.sku.localeCompare(b.sku, "en");
        case "on_hand":
          return mult * (a.on_hand_qty - b.on_hand_qty);
        case "held":
          return mult * (a.held_qty - b.held_qty);
        case "available":
          return mult * (a.available_qty - b.available_qty);
      }
    });
    return copy;
  }, [filteredItems, sortDir, sortField]);

  const pageSize = 20;
  const maxPage = Math.max(1, Math.ceil(sortedItems.length / pageSize));
  const safePage = Math.min(page, maxPage);
  const items = sortedItems.slice((safePage - 1) * pageSize, safePage * pageSize);

  function toggleSort(field: SortField) {
    if (sortField === field) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDir("asc");
    }
    setPage(1);
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  const oosCount = lowStock.filter((i) => i.available_qty <= 0).length;

  return (
    <StaffLayout activePath="/staff/inventory">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title="Tồn kho"
          crumbs={[{ label: "Staff", to: "/staff" }, { label: "Tồn kho" }]}
          subtitle={
            filteredItems.length === total
              ? `${total} biến thể`
              : `Đang hiển thị ${filteredItems.length} / ${total} biến thể`
          }
        />

        {lowStock.length > 0 ? (
          <div className="inv-low-panel">
            <div className="inv-low-head">
              <div className="inv-low-title">
                <AlertTriangle size={16} />
                <span>
                  <strong>{lowStock.length}</strong> biến thể dưới ngưỡng cảnh báo tồn thấp
                </span>
                {oosCount > 0 ? (
                  <span className="inv-low-oos-count">{oosCount} hết hàng</span>
                ) : null}
              </div>
              <div className="inv-low-actions">
                <Button
                  type="button"
                  className="btn-sm"
                  variant={lowStockOnly ? "primary" : "secondary"}
                  onClick={() => {
                    setLowStockOnly((v) => !v);
                    setPage(1);
                  }}
                >
                  <Filter size={13} />
                  {lowStockOnly ? "Hiện tất cả biến thể" : `Chỉ xem tồn thấp (${lowStock.length})`}
                </Button>
                <Button
                  type="button"
                  className="btn-sm"
                  variant="ghost"
                  onClick={() => setLowExpanded((v) => !v)}
                >
                  {lowExpanded ? (
                    <>
                      Thu gọn <ChevronUp size={14} />
                    </>
                  ) : (
                    <>
                      Xem danh sách <ChevronDown size={14} />
                    </>
                  )}
                </Button>
              </div>
            </div>

            {lowExpanded ? (
              <div className="inv-low-grid">
                {lowStock.map((i) => {
                  const isOos = i.available_qty <= 0;
                  const isActiveChip = filter.trim().toLowerCase() === i.sku.toLowerCase();
                  return (
                    <button
                      key={i.variant_id}
                      type="button"
                      className={`inv-low-chip ${isOos ? "oos" : ""} ${isActiveChip ? "active" : ""}`}
                      title={`${i.product_name ?? ""} ${i.variant_name ?? ""} — bấm để lọc trong bảng`}
                      onClick={() => {
                        setFilter(isActiveChip ? "" : i.sku);
                        setPage(1);
                      }}
                    >
                      <span className="inv-low-chip-main">
                        <span className="inv-low-chip-sku">{i.sku}</span>
                        <span className="inv-low-chip-name">
                          {i.product_name ?? i.variant_name ?? ""}
                        </span>
                      </span>
                      <span className={`inv-low-chip-qty ${isOos ? "oos" : ""}`}>
                        {i.available_qty}/{i.threshold}
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>
        ) : null}

        <div className="toolbar-filters" style={{ marginBottom: "var(--sp-3)" }}>
          <input
            aria-label="Tìm biến thể tồn kho"
            placeholder="Lọc nhanh theo tên sản phẩm hoặc SKU…"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setPage(1);
            }}
          />
          {filter || lowStockOnly || sortField ? (
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setFilter("");
                setLowStockOnly(false);
                setSortField(null);
                setPage(1);
              }}
            >
              Đặt lại
            </Button>
          ) : null}
        </div>

        {isLoading ? <Spinner /> : null}
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <SortableTh label="Sản phẩm" field="name" activeField={sortField} dir={sortDir} onToggle={toggleSort} />
                <SortableTh label="SKU" field="sku" activeField={sortField} dir={sortDir} onToggle={toggleSort} />
                <SortableTh label="Tồn thực tế" field="on_hand" activeField={sortField} dir={sortDir} onToggle={toggleSort} />
                <SortableTh label="Đang giữ" field="held" activeField={sortField} dir={sortDir} onToggle={toggleSort} />
                <SortableTh label="Khả dụng" field="available" activeField={sortField} dir={sortDir} onToggle={toggleSort} />
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && !isLoading ? (
                <tr>
                  <td colSpan={5}>
                    <EmptyState text="Không có biến thể phù hợp." />
                  </td>
                </tr>
              ) : (
                items.map((i) => {
                  const lowEntry = lowStockMap.get(i.variant_id);
                  const isOos = i.available_qty <= 0;
                  const isLow = !isOos && (!!lowEntry || i.available_qty <= 2);
                  return (
                    <tr
                      key={i.variant_id}
                      className={isOos ? "row-oos" : isLow ? "row-low" : ""}
                    >
                      <td>
                        {i.product_name} <span className="muted">{i.variant_name}</span>
                      </td>
                      <td style={{ fontFamily: "monospace", fontSize: "0.8rem" }}>{i.sku}</td>
                      <td>{i.on_hand_qty}</td>
                      <td>{i.held_qty}</td>
                      <td>
                        <span
                          style={{
                            fontWeight: 700,
                            marginRight: "0.4rem",
                            color: isOos ? "var(--danger)" : isLow ? "var(--warn)" : "var(--ok)",
                          }}
                        >
                          {i.available_qty}
                        </span>
                        {isOos ? (
                          <Chip tone="danger">Hết</Chip>
                        ) : isLow ? (
                          <Chip tone="warn">
                            {lowEntry ? `Thấp (≤${lowEntry.threshold})` : "Thấp"}
                          </Chip>
                        ) : null}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {maxPage > 1 ? (
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "var(--sp-3)" }}>
            <span className="muted" style={{ fontSize: "0.85rem" }}>
              Trang {safePage} / {maxPage}
            </span>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <Button variant="secondary" disabled={safePage <= 1} onClick={() => setPage((p) => p - 1)}>
                <ChevronLeft size={14} /> Trước
              </Button>
              <Button variant="secondary" disabled={safePage >= maxPage} onClick={() => setPage((p) => p + 1)}>
                Sau <ChevronRight size={14} />
              </Button>
            </div>
          </div>
        ) : null}

        <Card style={{ marginTop: "var(--sp-5)" }}>
          <SectionHeader title="Lịch sử biến động kho" />
          <table className="table">
            <thead>
              <tr>
                <th>Thời gian</th>
                <th>Biến thể</th>
                <th>Lý do</th>
                <th>Thay đổi</th>
                <th>Sau thay đổi</th>
              </tr>
            </thead>
            <tbody>
              {movements.map((m) => (
                <tr key={m.id}>
                  <td className="muted" style={{ fontSize: "0.8rem" }}>
                    {new Date(m.created_at).toLocaleString("vi-VN")}
                  </td>
                  <td style={{ fontSize: "0.82rem" }}>
                    {variantMetaMap.get(m.variant_id) ?? (
                      <span style={{ fontFamily: "monospace" }}>{m.variant_id}</span>
                    )}
                  </td>
                  <td><Chip tone="neutral">{stockMovementReasonLabel(m.reason)}</Chip></td>
                  <td style={{ fontWeight: 600, color: m.delta >= 0 ? "var(--ok)" : "var(--danger)" }}>
                    {m.delta >= 0 ? `+${m.delta}` : m.delta}
                  </td>
                  <td>{m.on_hand_after}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </StaffLayout>
  );
}
