import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShoppingCart, X, ChevronLeft, ChevronRight, AlertTriangle, Trash2 } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useCart } from "../lib/cart";
import {
  useCartQuery,
  useRemoveCartItemMutation,
  useUpdateCartItemMutation,
} from "../api/cart";
import { useToast } from "../lib/toast";
import { Alert, Button, PageHeader, useConfirm } from "../components";
import { formatVnd } from "../lib/formatters";
import { Spinner, EmptyState } from "./shared";

export function CartPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const confirmModal = useConfirm();
  const {
    imgMap,
    metaMap,
    ensureImages,
    selectedIds,
    toggleItemSelection,
    setAllSelected,
    removeIdsFromSelection,
    markSelectionTouched,
  } = useCart();
  const { data: cart, isLoading } = useCartQuery();
  const updateItem = useUpdateCartItemMutation();
  const removeItem = useRemoveCartItemMutation();

  useEffect(() => {
    markSelectionTouched();
  }, [markSelectionTouched]);

  useEffect(() => {
    if (cart?.items?.length) {
      void ensureImages(cart.items.map((i) => i.variant_id));
    }
  }, [cart?.items, ensureImages]);

  async function changeQty(itemId: string, qty: number) {
    if (!token || !Number.isFinite(qty) || qty < 1) return;
    const item = cart?.items.find((i) => i.id === itemId);
    const avail = item?.available_qty;
    try {
      await updateItem.mutateAsync({ item_id: itemId, quantity: Math.floor(qty) });
      if (avail != null && qty > avail) {
        push(
          "error",
          avail <= 0
            ? `${item?.variant_name ?? "Sản phẩm"} hiện đã hết hàng.`
            : `${item?.variant_name ?? "Sản phẩm"} chỉ còn ${avail} sản phẩm khả dụng.`,
        );
      }
    } catch (e) {
      push("error", (e as Error).message);
    }
  }

  function remove(itemId: string) {
    if (!token) return;
    confirmModal.request("Xoá sản phẩm này khỏi giỏ hàng?", async () => {
      try {
        await removeItem.mutateAsync(itemId);
        removeIdsFromSelection([itemId]);
        push("success", "Đã xoá khỏi giỏ.");
      } catch (e) {
        push("error", (e as Error).message);
      }
    });
  }

  function removeSelected() {
    if (!token || selectedItems.length === 0) return;
    const idsToDelete = selectedItems.map((it) => it.id);
    confirmModal.request(`Xoá ${idsToDelete.length} sản phẩm đã chọn khỏi giỏ hàng?`, async () => {
      try {
        for (const id of idsToDelete) {
          await removeItem.mutateAsync(id);
        }
        removeIdsFromSelection(idsToDelete);
        push("success", `Đã xoá ${idsToDelete.length} sản phẩm khỏi giỏ.`);
      } catch (e) {
        push("error", (e as Error).message);
      }
    });
  }

  const items = cart?.items ?? [];
  const selectedSet = new Set(selectedIds);
  const selectedItems = items.filter((it) => selectedSet.has(it.id));
  const allSelected = items.length > 0 && selectedItems.length === items.length;
  const selectedTotalVnd = selectedItems.reduce((sum, it) => sum + it.line_total_vnd, 0);
  const hasSelectedStockIssue = selectedItems.some(
    (it) => it.available_qty != null && it.quantity > it.available_qty,
  );
  const checkoutUrl = `/checkout?items=${encodeURIComponent(selectedItems.map((it) => it.id).join(","))}`;

  return (
    <div className="page page-compact">
      <PageHeader
        title="Giỏ hàng"
        crumbs={[{ label: "Trang chủ", to: "/" }, { label: "Giỏ hàng" }]}
        action={
          items.length > 0 ? (
            <Button variant="secondary" onClick={() => navigate("/")}>
              <ChevronLeft size={14} /> Tiếp tục mua
            </Button>
          ) : null
        }
      />

      {isLoading ? <Spinner /> : null}
      {items.length === 0 && !isLoading ? (
        <div>
          <EmptyState text="Giỏ hàng trống." icon={<ShoppingCart size={28} />} />
          <div style={{ marginTop: "0.75rem" }}>
            <Link to="/" className="btn btn-primary">
              Về trang chủ
            </Link>
          </div>
        </div>
      ) : null}

      {items.length > 0 ? (
        <div className="cart-layout">
          <div>
            <div className="cart-select-bar">
              <label className="cart-select-all">
                <input
                  type="checkbox"
                  checked={allSelected}
                  onChange={(e) => setAllSelected(e.target.checked)}
                />
                <span>Chọn tất cả ({items.length} sản phẩm đang lưu)</span>
              </label>
              {selectedItems.length > 0 ? (
                <button
                  type="button"
                  className="cart-clear-selected"
                  onClick={removeSelected}
                >
                  <Trash2 size={14} /> Xoá đã chọn ({selectedItems.length})
                </button>
              ) : null}
            </div>

            {items.map((it) => {
              const meta = metaMap[it.variant_id];
              const avail = it.available_qty;
              const overStock = avail != null && it.quantity > avail;
              const isSelected = selectedSet.has(it.id);
              const displayName = meta?.productName
                ? `${meta.productName} · ${it.variant_name ?? ""}`.replace(/\s*·\s*$/, "")
                : (it.variant_name ?? it.sku ?? "Sản phẩm");
              return (
                <div
                  key={it.id}
                  className={`cart-item ${isSelected ? "cart-item-selected" : ""} ${overStock ? "cart-item-row-error" : ""}`}
                >
                  <input
                    type="checkbox"
                    className="cart-item-check"
                    aria-label={`Chọn mua ${displayName}`}
                    checked={isSelected}
                    onChange={() => toggleItemSelection(it.id)}
                  />
                  {imgMap[it.variant_id] ? (
                    <img
                      src={imgMap[it.variant_id]!}
                      alt={displayName}
                      width={64}
                      height={64}
                      loading="lazy"
                      decoding="async"
                    />
                  ) : (
                    <div className="cart-item-thumb">IMG</div>
                  )}
                  <div className="cart-item-info">
                    <div className="cart-item-name">
                      {meta?.productPath ? (
                        <Link to={meta.productPath} style={{ color: "inherit", textDecoration: "none" }}>
                          {displayName}
                        </Link>
                      ) : (
                        displayName
                      )}
                    </div>
                    <div className="cart-item-meta">
                      {it.sku ? <span className="cart-item-sku">{it.sku}</span> : null}
                      {it.unit_price_vnd > 0 ? (
                        <span className="cart-unit-price">Đơn giá: {formatVnd(it.unit_price_vnd)}</span>
                      ) : null}
                    </div>
                    {avail != null && !overStock ? (
                      <div className="cart-item-stock-hint">
                        Kho còn: {avail} sản phẩm
                        {avail > 0 && it.quantity >= avail ? " · Đã chọn tối đa" : ""}
                      </div>
                    ) : null}
                    {overStock ? (
                      <div className="cart-item-stock-error" role="alert">
                        <AlertTriangle size={13} />
                        <span>
                          {avail <= 0
                            ? "Sản phẩm hiện đã hết hàng"
                            : `Vượt quá tồn kho (chỉ còn ${avail} sản phẩm)`}
                        </span>
                        {avail > 0 ? (
                          <button
                            type="button"
                            className="btn btn-sm btn-secondary"
                            onClick={() => void changeQty(it.id, avail)}
                          >
                            Đặt tối đa ({avail})
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                  <div className="cart-item-qty">
                    <button
                      type="button"
                      aria-label="Giảm số lượng"
                      onClick={() => void changeQty(it.id, it.quantity - 1)}
                      disabled={it.quantity <= 1}
                    >
                      −
                    </button>
                    <input
                      aria-label={"Số lượng " + (it.variant_name ?? it.sku ?? "sản phẩm")}
                      type="number"
                      min={1}
                      max={avail != null && avail > 0 ? avail : undefined}
                      value={it.quantity}
                      onChange={(e) => void changeQty(it.id, Number(e.target.value))}
                    />
                    <button
                      type="button"
                      aria-label="Tăng số lượng"
                      onClick={() => void changeQty(it.id, it.quantity + 1)}
                      disabled={avail != null && it.quantity >= avail}
                      title={avail != null && it.quantity >= avail ? `Chỉ còn ${avail} sản phẩm khả dụng` : undefined}
                    >
                      +
                    </button>
                  </div>
                  <div className="cart-item-price">{formatVnd(it.line_total_vnd)}</div>
                  <button type="button" className="cart-item-remove" onClick={() => remove(it.id)} title="Xoá">
                    <X size={14} />
                  </button>
                </div>
              );
            })}
          </div>

          <div className="cart-summary">
            <div className="cart-summary-head">
              <h3 style={{ color: "var(--muted)", fontSize: "0.95rem", margin: 0 }}>Tóm tắt đơn hàng</h3>
              <span className="cart-summary-badge">Đã chọn {selectedItems.length}/{items.length}</span>
            </div>
            {selectedItems.length === 0 ? (
              <div className="cart-summary-empty">
                Tick chọn sản phẩm ở danh sách bên trái để tính tiền và đặt hàng. Bạn có thể lưu lại các món chưa mua ngay trong giỏ.
              </div>
            ) : (
              selectedItems.map((it) => {
                const meta = metaMap[it.variant_id];
                const label = meta?.productName
                  ? `${meta.productName} (${it.variant_name ?? it.sku})`
                  : (it.variant_name ?? it.sku);
                return (
                  <div key={it.id} className="cart-summary-row">
                    <span className="muted" style={{ fontSize: "0.85rem" }}>
                      {label} × {it.quantity}
                    </span>
                    <span>{formatVnd(it.line_total_vnd)}</span>
                  </div>
                );
              })
            )}
            <div className="cart-summary-row cart-summary-total">
              <span>Tổng cộng</span>
              <span>{formatVnd(selectedTotalVnd)}</span>
            </div>
            {hasSelectedStockIssue ? (
              <Alert kind="error">
                Sản phẩm đã chọn vượt quá số lượng khả dụng. Vui lòng điều chỉnh trước khi đặt hàng.
              </Alert>
            ) : null}
            <div className="cart-actions" style={{ marginTop: "0.5rem" }}>
              {selectedItems.length === 0 || hasSelectedStockIssue ? (
                <Button variant="primary" disabled style={{ width: "100%" }}>
                  {selectedItems.length === 0
                    ? "Chọn sản phẩm để đặt hàng"
                    : "Điều chỉnh tồn kho để đặt hàng"}{" "}
                  <ChevronRight size={14} />
                </Button>
              ) : (
                <Link to={checkoutUrl} className="btn btn-primary" style={{ width: "100%" }}>
                  Tiến hành đặt hàng ({selectedItems.length}) <ChevronRight size={14} />
                </Link>
              )}
            </div>
          </div>
        </div>
      ) : null}
      {confirmModal.node}
    </div>
  );
}
