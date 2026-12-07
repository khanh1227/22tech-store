import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Search, Check, X, Plus, FileText } from "lucide-react";
import { useAuth } from "../lib/auth";
import {
  useStaffCounterSaleMutation,
  useStaffProductsQuery,
} from "../api/staff";
import { api, newIdempotencyKey } from "../lib/api";
import { useToast } from "../lib/toast";
import { Card, Button, Alert, Chip, SectionHeader, PageHeader } from "../components";
import { formatVnd } from "../lib/formatters";
import { StaffLayout } from "./staff_layout";
import { useFeatures } from "../api/features";
import { COUNTER_DISABLED_MESSAGE } from "../disabledFeature";
import { Spinner } from "./shared";

type CounterVariant = { img: string | null; name: string; sku: string; stock: number; price: number };

export function CounterSalePage() {
  const { data, isPending, isError } = useFeatures();
  if (data?.counter_sale) return <CounterSaleForm />;

  return (
    <StaffLayout activePath="/staff/counter-sale">
      <div className="page">
        <PageHeader title="Bán tại quầy" crumbs={[{ label: "Nhân viên", to: "/staff" }, { label: "Bán tại quầy" }]} />
        {isPending ? <Spinner /> : (
          <Alert kind="info">{isError ? "Không tải được cấu hình tính năng." : COUNTER_DISABLED_MESSAGE}</Alert>
        )}
      </div>
    </StaffLayout>
  );
}

function CounterSaleForm() {
  const { token } = useAuth();
  const { push } = useToast();
  const [lines, setLines] = useState<{ variant_id: string; quantity: number }[]>([
    { variant_id: "", quantity: 1 },
  ]);
  const [search, setSearch] = useState("");
  const [scannedVariants, setScannedVariants] = useState<Record<string, CounterVariant>>({});
  const [lastOrderId, setLastOrderId] = useState<string | null>(null);
  const idemKeyRef = useRef<string>(newIdempotencyKey());

  const { data: products } = useStaffProductsQuery();
  const counterSale = useStaffCounterSaleMutation();

  const variantMap = new Map(Object.entries(scannedVariants));
  (products?.items ?? []).forEach((p) => {
    p.variants.forEach((v) => {
      variantMap.set(v.id, {
        img: p.images?.[0]?.url_320 ?? p.image_url,
        name: `${p.name} ${v.variant_name}`,
        sku: v.sku,
        stock: p.status === "ACTIVE" && v.status === "ACTIVE" ? v.available_qty ?? 0 : 0,
        price: v.price_vnd,
      });
    });
  });

  const searchResults = search.trim()
    ? [...variantMap.entries()].filter(
        ([, v]) =>
          v.name.toLowerCase().includes(search.toLowerCase()) ||
          v.sku.toLowerCase().includes(search.toLowerCase()),
      )
    : [];

  function addLine(variantId: string, stock: number) {
    const index = lines.findIndex((line) => line.variant_id === variantId);
    if (stock <= (lines[index]?.quantity ?? 0)) {
      push("error", "Số lượng bán vượt quá tồn kho khả dụng.");
      return false;
    }
    const next = [...lines];
    if (index >= 0) {
      next[index] = { ...next[index], quantity: next[index].quantity + 1 };
    } else {
      const emptyIdx = next.findIndex((l) => !l.variant_id);
      if (emptyIdx >= 0) {
        next[emptyIdx] = { variant_id: variantId, quantity: 1 };
      } else {
        next.push({ variant_id: variantId, quantity: 1 });
      }
    }
    setLines(next);
    idemKeyRef.current = newIdempotencyKey();
    setSearch("");
    return true;
  }

  async function submit() {
    if (!token || counterSale.isPending) return;
    const items = lines
      .filter((l) => l.variant_id)
      .map((l) => ({ variant_id: l.variant_id, quantity: l.quantity }));
    if (items.length === 0) {
      push("error", "Chưa chọn sản phẩm.");
      return;
    }
    try {
      const created = await counterSale.mutateAsync({
        items,
        idempotencyKey: idemKeyRef.current,
      });
      idemKeyRef.current = newIdempotencyKey();
      setLastOrderId(created.id);
      push("success", `Đã tạo đơn tại quầy ${created.order_code}.`);
      setLines([{ variant_id: "", quantity: 1 }]);
      setScannedVariants({});
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  async function scanSubmit() {
    const code = search.trim();
    if (!code || !token) return;
    try {
      const found = await api.staffVariantLookup(token, code);
      const stock = found.status === "ACTIVE" ? found.available_qty : 0;
      if (!addLine(found.variant_id, stock)) return;
      setScannedVariants((variants) => ({
        ...variants,
        [found.variant_id]: {
          img: found.image_url ?? null,
          name: `${found.product_name} ${found.variant_name}`,
          sku: found.sku,
          stock,
          price: found.price_vnd,
        },
      }));
      push("success", `Đã thêm ${found.sku}`);
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  async function openReceipt(orderId: string) {
    if (!token) return;
    try {
      const htmlText = await api.staffOrderReceiptHtml(token, orderId);
      const blob = new Blob([htmlText], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener");
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  const total = lines.reduce((sum, l) => {
    const v = variantMap.get(l.variant_id);
    return sum + (v ? v.price * l.quantity : 0);
  }, 0);

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">Vui lòng <Link to="/login">đăng nhập</Link>.</Alert>
      </div>
    );

  return (
    <StaffLayout activePath="/staff/counter-sale">
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title="Bán tại quầy"
          crumbs={[{ label: "Staff", to: "/staff" }, { label: "Bán tại quầy" }]}
        />

        <div className="pos-layout">
          <div>
            <Card style={{ marginBottom: "var(--sp-4)" }}>
              <div style={{ position: "relative" }}>
                <input
                  aria-label="Tìm sản phẩm hoặc quét SKU"
            placeholder="Quét mã vạch / SKU (Enter để thêm) hoặc tìm tên…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void scanSubmit();
                    }
                  }}
                  style={{ width: "100%", padding: "0.5rem 0.8rem", paddingLeft: "2.2rem" }}
                />
                <Search
                  size={16}
                  style={{
                    position: "absolute",
                    left: 10,
                    top: "50%",
                    transform: "translateY(-50%)",
                    color: "var(--muted)",
                  }}
                />
              </div>
              {searchResults.length > 0 ? (
                <div style={{ marginTop: "0.5rem", display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                  {searchResults.slice(0, 8).map(([id, v]) => (
                    <Chip key={id} tone={v.stock <= 0 ? "danger" : v.stock <= 2 ? "warn" : "ok"}>
                      <button
                        onClick={() => addLine(id, v.stock)}
                        disabled={v.stock <= 0}
                        style={{
                          background: "none",
                          border: "none",
                          cursor: "pointer",
                          color: "inherit",
                          display: "flex",
                          alignItems: "center",
                          gap: "0.3rem",
                        }}
                      >
                        {v.sku} {v.stock <= 0 ? "(hết)" : ""}
                      </button>
                    </Chip>
                  ))}
                </div>
              ) : null}
            </Card>

            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {lines.map((l, i) => {
                const v = variantMap.get(l.variant_id);
                return (
                  <div key={i} className="counter-line">
                    <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flex: 1 }}>
                      {v?.img ? (
                        <img
                          src={v.img}
                          alt={v.name}
                          width={48}
                          height={48}
                          loading="lazy"
                          decoding="async"
                          className="counter-variant-img"
                        />
                      ) : (
                        <div
                          style={{
                            width: 48,
                            height: 48,
                            borderRadius: 6,
                            background: "var(--bg)",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            fontSize: "0.75rem",
                            color: "var(--muted)",
                          }}
                        >
                          IMG
                        </div>
                      )}
                      <div className="counter-variant-info" style={{ flex: 1 }}>
                        <div className="counter-variant-name">
                          {v?.name ?? "— Chọn sản phẩm —"}
                        </div>
                        {v?.sku ? <div className="counter-variant-sku">{v.sku}</div> : null}
                        {v ? (
                          <div
                            className={`counter-variant-stock ${
                              v.stock <= 0 ? "oos" : v.stock <= 2 ? "low" : ""
                            }`}
                          >
                            {v.stock <= 0 ? "Hết hàng" : `Còn ${v.stock}`}
                          </div>
                        ) : null}
                      </div>
                    </div>
                    <input
                      aria-label="Số lượng bán"
            type="number"
                      min={1}
                      value={l.quantity}
                      onChange={(e) => {
                        const next = [...lines];
                        next[i] = { ...next[i], quantity: Math.max(1, Number(e.target.value)) };
                        setLines(next);
                        idemKeyRef.current = newIdempotencyKey();
                      }}
                      className="counter-line-qty"
                    />
                    <button
                      aria-label={`Xóa dòng ${i + 1}`}
                      onClick={() => {
                        setLines(
                          lines.length > 1
                            ? lines.filter((_, j) => j !== i)
                            : [{ variant_id: "", quantity: 1 }],
                        );
                        idemKeyRef.current = newIdempotencyKey();
                      }}
                      style={{
                        background: "none",
                        border: "none",
                        cursor: "pointer",
                        color: "var(--muted)",
                      }}
                    >
                      <X size={14} />
                    </button>
                    <div
                      style={{
                        minWidth: 100,
                        textAlign: "right",
                        fontWeight: 600,
                        fontSize: "0.9rem",
                      }}
                    >
                      {v ? formatVnd(v.price * l.quantity) : ""}
                    </div>
                  </div>
                );
              })}
              <Button
                variant="secondary"
                onClick={() => setLines([...lines, { variant_id: "", quantity: 1 }])}
              >
                <Plus size={14} /> Thêm dòng
              </Button>
            </div>
          </div>

          <div style={{ position: "sticky", top: "var(--sp-5)" }}>
            <Card>
              <SectionHeader title="Hóa đơn tạm tính" />
              <div className="counter-total">
                <div>
                  <div className="muted" style={{ fontSize: "0.85rem" }}>
                    Tổng cộng
                  </div>
                  <div className="amount">{formatVnd(total)}</div>
                </div>
                <Button
                  variant="primary"
                  onClick={() => void submit()}
                  disabled={counterSale.isPending || lines.every((l) => !l.variant_id)}
                >
                  {counterSale.isPending ? "Đang xử lý…" : "Xác nhận bán & thu tiền"} <Check size={16} />
                </Button>
                {lastOrderId ? (
                  <Button variant="secondary" onClick={() => void openReceipt(lastOrderId)}>
                    <FileText size={16} /> In hoá đơn
                  </Button>
                ) : null}
              </div>
            </Card>
          </div>
        </div>
      </div>
    </StaffLayout>
  );
}
