import { productPath, publicUrl, Seo } from "../components/storefront/Seo";
import { useEffect, useState, useRef } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ShoppingCart,
  Zap,
  Truck,
  Shield,
  Package,
  Check,
  ChevronLeft,
  ChevronRight,
  Info,
  ZoomIn,
  ZoomOut,
  Maximize2,
  X,
  RefreshCw,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import { useProductQuery, useProductsQuery } from "../api/catalog";
import { useAddCartItemMutation } from "../api/cart";
import { useFeatures } from "../api/features";
import { useToast } from "../lib/toast";
import { Button, Alert, FocusDialog, PageHeader } from "../components";
import { ProductImg } from "../components/common/ProductImg";
import { formatVnd } from "../lib/formatters";
import { triggerFlyToCart } from "../lib/effects";
import { Spinner, EmptyState, usePathParam } from "./shared";
import type { ProductImage } from "../lib/types";

const GALLERY_LABELS = [
  "Ảnh chính diện",
  "Phân rã linh kiện (Exploded View)",
  "Lắp đặt thực tế / Bo mạch chủ",
  "Hộp đựng & Phụ kiện",
  "Chi tiết góc cạnh",
];

function renderDescription(text: string) {
  if (!text) return null;
  const lines = text.split("\n");
  const elements: React.ReactNode[] = [];
  let currentList: string[] = [];

  const formatInline = (text: string) =>
    text.split(/\*\*(.*?)\*\*/g).map((part, index) =>
      index % 2 === 1 ? <strong key={index}>{part}</strong> : part,
    );

  const flushList = (keyPrefix: string) => {
    if (currentList.length > 0) {
      elements.push(
        <ul key={`${keyPrefix}-list`}>
          {currentList.map((item, i) => (
            <li key={i}>{formatInline(item)}</li>
          ))}
        </ul>,
      );
      currentList = [];
    }
  };

  lines.forEach((line, index) => {
    const trimmed = line.trim();
    if (!trimmed) {
      flushList(`flush-${index}`);
      return;
    }
    if (trimmed.startsWith("### ")) {
      flushList(`h3-${index}`);
      elements.push(<h3 key={`h3-${index}`}>{trimmed.replace("### ", "")}</h3>);
    } else if (trimmed.startsWith("## ")) {
      flushList(`h2-${index}`);
      elements.push(<h3 key={`h2-${index}`}>{trimmed.replace("## ", "")}</h3>);
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      currentList.push(trimmed.slice(2));
    } else {
      flushList(`p-${index}`);
      elements.push(
        <p key={`p-${index}`}>{formatInline(trimmed)}</p>,
      );
    }
  });
  flushList("final");
  return <div className="pd-markdown">{elements}</div>;
}

export function ProductDetailPage() {
  const id = usePathParam("id");
  return <ProductDetailContent key={id} id={id} />;
}

function ProductDetailContent({ id }: { id: string }) {
  const { token } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const addCartItem = useAddCartItemMutation();
  const [variantId, setVariantId] = useState("");
  const [qty, setQty] = useState(1);
  const [selectedImgIdx, setSelectedImgIdx] = useState(0);
  const [activeTab, setActiveTab] = useState<"overview" | "specs" | "warranty">("overview");

  const [isLensActive, setIsLensActive] = useState(true);
  const [zoomFactor, setZoomFactor] = useState(2.5);
  const [isHovering, setIsHovering] = useState(false);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0, containerW: 0, containerH: 0 });
  const [isLightboxOpen, setIsLightboxOpen] = useState(false);
  const [lightboxZoom, setLightboxZoom] = useState(1);
  const galleryContainerRef = useRef<HTMLDivElement>(null);

  const { data: product, isLoading, error } = useProductQuery(id);
  const { data: features } = useFeatures();
  const pickupHoldHours = features?.pickup_hold_hours;
  const { data: related } = useProductsQuery(
    { category_id: product?.category_id, page_size: "4" },
    !!product?.category_id,
  );

  const selectedVariantId =
    variantId ||
    (product?.variants.find((v) => (v.available_qty ?? 0) > 0) ?? product?.variants[0])?.id ||
    "";

  const structuredImages: ProductImage[] = product?.images ?? [];
  const legacyImages: string[] =
    product?.gallery_urls && product.gallery_urls.length > 0
      ? product.gallery_urls
      : product?.image_url
        ? [product.image_url]
        : [];
  const totalImages = structuredImages.length > 0 ? structuredImages.length : legacyImages.length;

  useEffect(() => {
    if (!isLightboxOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") {
        setSelectedImgIdx((prev) => (prev > 0 ? prev - 1 : Math.max(0, totalImages - 1)));
      } else if (e.key === "ArrowRight") {
        setSelectedImgIdx((prev) => (prev < totalImages - 1 ? prev + 1 : 0));
      } else if (e.key === "+" || e.key === "=") {
        setLightboxZoom((z) => Math.min(3, +(z + 0.5).toFixed(1)));
      } else if (e.key === "-") {
        setLightboxZoom((z) => Math.max(1, +(z - 0.5).toFixed(1)));
      } else if (e.key === "0") {
        setLightboxZoom(1);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isLightboxOpen, totalImages]);

  const currentVariant = product?.variants.find((v) => v.id === selectedVariantId) ?? null;
  const maxAvailQty = currentVariant?.available_qty ?? null;
  const effectiveQty = maxAvailQty != null && maxAvailQty > 0 ? Math.min(qty, maxAvailQty) : qty;

  async function addToCart(e?: React.MouseEvent<HTMLElement>) {
    if (!token) {
      push("error", "Vui lòng đăng nhập để thêm vào giỏ.");
      navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
      return;
    }
    if (!selectedVariantId) {
      push("error", "Vui lòng chọn cấu hình.");
      return;
    }
    if (maxAvailQty != null && effectiveQty > maxAvailQty) {
      push("error", `Chỉ còn ${maxAvailQty} sản phẩm khả dụng.`);
      return;
    }
    try {
      if (e?.currentTarget) {
        triggerFlyToCart(e.currentTarget, currentImg);
      }
      await addCartItem.mutateAsync({
        variant_id: selectedVariantId,
        quantity: effectiveQty,
        unit_price_vnd: currentVariant?.price_vnd,
        variant_name: currentVariant?.variant_name,
        sku: currentVariant?.sku,
      });
      push("success", "Đã thêm vào giỏ hàng.");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  async function buyNow() {
    if (!token) {
      push("error", "Vui lòng đăng nhập để mua.");
      navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
      return;
    }
    if (!selectedVariantId) {
      push("error", "Vui lòng chọn cấu hình.");
      return;
    }
    if (maxAvailQty != null && effectiveQty > maxAvailQty) {
      push("error", `Chỉ còn ${maxAvailQty} sản phẩm khả dụng.`);
      return;
    }
    try {
      const updatedCart = await addCartItem.mutateAsync({
        variant_id: selectedVariantId,
        quantity: effectiveQty,
        unit_price_vnd: currentVariant?.price_vnd,
        variant_name: currentVariant?.variant_name,
        sku: currentVariant?.sku,
      });
      const targetItem = updatedCart.items.find((i) => i.variant_id === selectedVariantId);
      navigate(targetItem ? `/checkout?items=${encodeURIComponent(targetItem.id)}` : "/checkout");
    } catch (err) {
      push("error", (err as Error).message);
    }
  }

  const outOfStockAll = product ? product.variants.every((v) => (v.available_qty ?? 0) <= 0) : false;
  const relatedProducts = (related?.items ?? []).filter((p) => p.id !== product?.id);

  const currentStructuredImg = structuredImages[selectedImgIdx] ?? structuredImages[0] ?? null;
  const currentImg = currentStructuredImg?.url_800 ?? legacyImages[selectedImgIdx] ?? legacyImages[0] ?? "";
  const currentHighResImg = currentStructuredImg?.url_1600 ?? currentImg;
  const currentCaption =
    currentStructuredImg?.alt ||
    GALLERY_LABELS[selectedImgIdx] ||
    `Góc xem ${selectedImgIdx + 1}`;

  const stockState = currentVariant
    ? (currentVariant.available_qty ?? 0) <= 0
      ? "oos"
      : (currentVariant.available_qty ?? 0) <= 3
        ? "low"
        : "ok"
    : "ok";

  const stockText = currentVariant
    ? (currentVariant.available_qty ?? 0) <= 0
      ? "Hết hàng"
      : (currentVariant.available_qty ?? 0) <= 3
        ? `Chỉ còn ${currentVariant.available_qty} sản phẩm`
        : "Còn hàng (Sẵn sàng giao)"
    : "";


  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!galleryContainerRef.current) return;
    const rect = galleryContainerRef.current.getBoundingClientRect();
    setMousePos({
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      containerW: rect.width,
      containerH: rect.height,
    });
  };

  const lensRadius = 95;
  const lensDiameter = 190;
  const contW = mousePos.containerW || 500;
  const contH = mousePos.containerH || 375;
  const lensLeft = Math.max(0, Math.min(contW - lensDiameter, mousePos.x - lensRadius));
  const lensTop = Math.max(0, Math.min(contH - lensDiameter, mousePos.y - lensRadius));
  const bgW = contW * zoomFactor;
  const bgH = contH * zoomFactor;
  const bgX = -(mousePos.x * zoomFactor - lensRadius);
  const bgY = -(mousePos.y * zoomFactor - lensRadius);

  if (product?.slug && productPath(product) !== location.pathname) {
    return <Navigate replace to={productPath(product) + location.search + location.hash} />;
  }

  const description = product?.description?.replace(/[#*]+/g, "").replace(/\s+/g, " ").trim().slice(0, 160)
    || (product ? `Xem thông số, giá và tình trạng hàng của ${product.name} tại 22Tech.` : "Xem sản phẩm tại 22Tech.");
  const image = structuredImages[0]?.url_800 ?? legacyImages[0];
  const canonical = product ? productPath(product) : location.pathname;
  const structured = product && {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    description,
    image: image ? publicUrl(image) : undefined,
    brand: product.brand ? { "@type": "Brand", name: product.brand } : undefined,
    offers: product.variants.map((variant) => ({
      "@type": "Offer",
      sku: variant.sku,
      url: publicUrl(canonical),
      price: variant.price_vnd,
      priceCurrency: "VND",
      availability: (variant.available_qty ?? 0) > 0 ? "https://schema.org/InStock" : "https://schema.org/OutOfStock",
    })),
  };

  return (
    <div className="page">
      <Seo title={product?.name ?? "Sản phẩm"} description={description} path={canonical} image={image} product={structured} />
      <PageHeader
        crumbs={[
          { label: "Trang chủ", to: "/" },
          ...(product?.brand ? [{ label: product.brand }] : []),
          ...(product?.name ? [{ label: product.name }] : []),
        ]}
      />
      {isLoading ? <Spinner /> : null}
      <Alert kind="error">{error ? (error as Error).message : ""}</Alert>

      {product ? (
        <>
          <div className="product-detail">
            <div className="pd-gallery">
              <div
                ref={galleryContainerRef}
                className="pd-gallery-main"
                onMouseEnter={() => setIsHovering(true)}
                onMouseLeave={() => setIsHovering(false)}
                onMouseMove={handleMouseMove}
                onClick={() => {
                  setIsLightboxOpen(true);
                  setLightboxZoom(1);
                }}
                title="Click để xem toàn màn hình hoặc rê chuột để soi kính lúp"
              >
                {currentStructuredImg || currentImg ? (
                  <ProductImg
                    key={currentImg}
                    image={currentStructuredImg}
                    fallbackUrl={currentImg}
                    alt={`${product.name} - ${currentCaption}`}
                    width={800}
                    height={600}
                    sizes="(max-width: 768px) 100vw, 560px"
                    loading="eager"
                  />
                ) : (
                  <div className="thumb-fallback" style={{ height: "100%", width: "100%" }}>IMG</div>
                )}

                <div className="pd-gallery-tools">
                  <div className="pd-gallery-tools-group">
                    <button
                      type="button"
                      className={`pd-tool-btn ${isLensActive ? "active" : ""}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setIsLensActive((v) => !v);
                      }}
                      title={isLensActive ? "Tắt kính lúp soi chi tiết" : "Bật kính lúp soi chi tiết"}
                    >
                      <ZoomIn size={14} />
                      <span>{isLensActive ? "Kính lúp ON" : "Kính lúp OFF"}</span>
                    </button>

                    {isLensActive && (
                      <div className="pd-zoom-pills" onClick={(e) => e.stopPropagation()}>
                        {([2, 2.5, 3] as const).map((z) => (
                          <button
                            key={z}
                            type="button"
                            className={`pd-zoom-pill ${zoomFactor === z ? "active" : ""}`}
                            onClick={() => setZoomFactor(z)}
                            title={`Mức phóng đại ${z}x`}
                          >
                            {z}x
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    className="pd-tool-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      setIsLightboxOpen(true);
                      setLightboxZoom(1);
                    }}
                    title="Phóng to ảnh toàn màn hình"
                  >
                    <Maximize2 size={13} />
                    <span>Toàn màn hình</span>
                  </button>
                </div>

                {isHovering && isLensActive && currentHighResImg && (
                  <div
                    className="pd-lens"
                    style={{
                      left: `${lensLeft}px`,
                      top: `${lensTop}px`,
                      backgroundImage: `url("${currentHighResImg}")`,
                      backgroundSize: `${bgW}px ${bgH}px`,
                      backgroundPosition: `${bgX}px ${bgY}px`,
                    }}
                  >
                    <span className="pd-lens-badge">{zoomFactor}x</span>
                  </div>
                )}

                {totalImages > 1 && (
                  <div className="pd-gallery-caption">
                    <Info size={13} />
                    <span>{currentCaption} ({selectedImgIdx + 1}/{totalImages})</span>
                  </div>
                )}

                {totalImages > 1 && (
                  <>
                    <button
                      type="button"
                      className="pd-gallery-nav prev"
                      title="Ảnh trước"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedImgIdx((prev) => (prev > 0 ? prev - 1 : totalImages - 1));
                      }}
                    >
                      <ChevronLeft size={18} />
                    </button>
                    <button
                      type="button"
                      className="pd-gallery-nav next"
                      title="Ảnh tiếp"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedImgIdx((prev) => (prev < totalImages - 1 ? prev + 1 : 0));
                      }}
                    >
                      <ChevronRight size={18} />
                    </button>
                  </>
                )}
              </div>

              {totalImages > 1 && (
                <div className="pd-gallery-thumbs">
                  {(structuredImages.length > 0
                    ? structuredImages.map((img, idx) => ({
                        key: img.id,
                        img,
                        url: img.url_320,
                        idx,
                      }))
                    : legacyImages.map((url, idx) => ({
                        key: url,
                        img: null as ProductImage | null,
                        url,
                        idx,
                      }))
                  ).map((item) => (
                    <button
                      key={item.key}
                      type="button"
                      className={`pd-gallery-thumb ${item.idx === selectedImgIdx ? "active" : ""}`}
                      onClick={() => setSelectedImgIdx(item.idx)}
                      title={GALLERY_LABELS[item.idx] ?? `Góc xem ${item.idx + 1}`}
                    >
                      <ProductImg
                        image={item.img}
                        fallbackUrl={item.url}
                        alt={`Ảnh thu nhỏ ${item.idx + 1}`}
                        width={80}
                        height={80}
                        sizes="80px"
                        loading="lazy"
                      />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="pd-info">
              {product.brand && <div className="pd-brand-tag">{product.brand}</div>}

              <h1>{product.name}</h1>

              <div className="pd-pricing-card">
                <span className="pd-price-current">
                  {selectedVariantId && currentVariant
                    ? formatVnd(currentVariant.price_vnd)
                    : product.variants.length > 0
                      ? `từ ${formatVnd(Math.min(...product.variants.map((v) => v.price_vnd)))}`
                      : "Liên hệ"}
                </span>

                {currentVariant && (
                  <div className={`pd-stock-pill ${stockState}`}>
                    <span style={{ fontSize: "1.1rem", lineHeight: 0.8 }}>●</span>
                    <span>{stockText}</span>
                  </div>
                )}
              </div>

              {outOfStockAll && (
                <Alert kind="warning">Sản phẩm này tạm thời hết hàng toàn bộ. Quý khách vui lòng chọn sản phẩm khác.</Alert>
              )}

              <div style={{ marginTop: "var(--sp-2)" }}>
                <div style={{ fontSize: ".85rem", fontWeight: 600, color: "var(--text)", marginBottom: ".5rem" }}>
                  Chọn cấu hình / phiên bản
                </div>
                <div className="variant-pills">
                  {product.variants.map((v) => {
                    const avail = (v.available_qty ?? 0) > 0;
                    const isActive = selectedVariantId === v.id;
                    return (
                      <button
                        key={v.id}
                        type="button"
                        className={`variant-pill ${isActive ? "active" : ""} ${!avail ? "disabled" : ""}`}
                        onClick={() => avail && setVariantId(v.id)}
                        disabled={!avail}
                      >
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%" }}>
                          <span className="vp-name">{v.variant_name}</span>
                          {isActive && <Check size={14} style={{ color: "var(--primary)" }} />}
                        </div>
                        <span className="vp-price">{formatVnd(v.price_vnd)}</span>
                        <span className="vp-sku">{v.sku}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="pd-actions" style={{ marginTop: "var(--sp-3)" }}>
                <div className="qty-stepper">
                  <button type="button" aria-label="Giảm số lượng" onClick={() => setQty(Math.max(1, effectiveQty - 1))} disabled={effectiveQty <= 1}>−</button>
                  <span className="qs-val">{effectiveQty}</span>
                  <button
                    type="button"
                    aria-label="Tăng số lượng"
                    onClick={() => setQty(maxAvailQty != null ? Math.min(maxAvailQty, effectiveQty + 1) : effectiveQty + 1)}
                    disabled={!selectedVariantId || outOfStockAll || (maxAvailQty != null && effectiveQty >= maxAvailQty)}
                  >+</button>
                </div>
                <Button
                  variant="primary"
                  onClick={addToCart}
                  disabled={!selectedVariantId || outOfStockAll || (maxAvailQty != null && maxAvailQty <= 0)}
                  style={{ flex: 1, minWidth: "150px" }}
                >
                  <ShoppingCart size={16} /> Thêm vào giỏ
                </Button>
                <Button
                  variant="outline"
                  onClick={buyNow}
                  disabled={!selectedVariantId || outOfStockAll || (maxAvailQty != null && maxAvailQty <= 0)}
                  style={{ flex: 1, minWidth: "150px" }}
                >
                  <Zap size={16} /> Mua ngay
                </Button>
              </div>
              {maxAvailQty != null && maxAvailQty > 0 && effectiveQty >= maxAvailQty ? (
                <div className="muted" style={{ fontSize: "0.8rem", marginTop: "0.35rem" }}>
                  Đã đạt tối đa số lượng khả dụng ({maxAvailQty} sản phẩm).
                </div>
              ) : null}

              <div className="pd-trust-grid">
                <div className="pd-trust-item">
                  <Truck size={18} className="pd-trust-icon" />
                  <div>
                    <div className="pd-trust-title">Giao tận nơi</div>
                    <div className="pd-trust-desc">Thanh toán qua VNPAY hoặc khi nhận hàng (COD).</div>
                  </div>
                </div>
                <div className="pd-trust-item">
                  <Package size={18} className="pd-trust-icon" />
                  <div>
                    <div className="pd-trust-title">Nhận tại cửa hàng</div>
                    <div className="pd-trust-desc">
                      {pickupHoldHours != null && `Giữ hàng ${pickupHoldHours} giờ kể từ khi đơn sẵn sàng. `}
                      Thanh toán qua VNPAY{features?.pay_at_store ? " hoặc tại cửa hàng" : ""}.
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="pd-tabs-container">
            <div className="pd-tabs-nav">
              <button
                type="button"
                className={`pd-tab-btn ${activeTab === "overview" ? "active" : ""}`}
                onClick={() => setActiveTab("overview")}
              >
                <Info size={16} />
                Đặc điểm nổi bật &amp; Mô tả
              </button>
              <button
                type="button"
                className={`pd-tab-btn ${activeTab === "specs" ? "active" : ""}`}
                onClick={() => setActiveTab("specs")}
              >
                <Package size={16} />
                Thông số kỹ thuật {currentVariant ? `(${currentVariant.variant_name})` : ""}
              </button>
              <button
                type="button"
                className={`pd-tab-btn ${activeTab === "warranty" ? "active" : ""}`}
                onClick={() => setActiveTab("warranty")}
              >
                <Shield size={16} />
                Hỗ trợ bảo hành
              </button>
            </div>

            <div className="pd-tab-pane">
              {activeTab === "overview" && (
                <div>
                  {product.description ? (
                    renderDescription(product.description)
                  ) : (
                    <p className="muted">Chưa có bài viết mô tả chi tiết cho sản phẩm này.</p>
                  )}
                </div>
              )}

              {activeTab === "specs" && (
                <div>
                  {currentVariant && (currentVariant.specs ?? []).length > 0 ? (
                    <table className="table">
                      <thead>
                        <tr>
                          <th style={{ width: "35%" }}>Thông số</th>
                          <th>Giá trị chi tiết</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(currentVariant.specs ?? []).map((s) => (
                          <tr key={s.definition_id}>
                            <td style={{ fontWeight: 600 }}>{s.name}{s.unit ? ` (${s.unit})` : ""}</td>
                            <td>{s.value_text}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <EmptyState text="Biến thể hiện tại chưa được cập nhật danh sách thông số kỹ thuật." />
                  )}
                </div>
              )}

              {activeTab === "warranty" && (
                <div className="pd-warranty-info">
                  <h4 style={{ marginTop: 0, marginBottom: "0.75rem" }}>Chính sách bảo hành chính hãng tại 22Tech</h4>
                  <ul style={{ paddingLeft: "1.25rem", lineHeight: 1.7, margin: 0 }}>
                    <li><strong>Đổi mới 30 ngày đầu:</strong> Hỗ trợ 1 đổi 1 nếu sản phẩm phát sinh lỗi phần cứng từ nhà sản xuất (còn đầy đủ hộp và phụ kiện).</li>
                    <li><strong>Bảo hành chính hãng:</strong> Thời hạn 12 - 36 tháng tùy theo từng dòng sản phẩm (xem chi tiết tại mục Thông số kỹ thuật hoặc phiếu bảo hành điện tử).</li>
                    <li><strong>Điều kiện bảo hành:</strong> Sản phẩm còn nguyên tem niêm phong, không có dấu hiệu rơi vỡ, vào nước, cháy nổ hoặc tự ý tháo mở.</li>
                    <li><strong>Hỗ trợ tiếp nhận:</strong> Mang sản phẩm trực tiếp đến cửa hàng hoặc liên hệ hotline CSKH <strong>1900 2288</strong> (8:30 - 21:00 hằng ngày) để được hướng dẫn gửi bảo hành nhanh.</li>
                  </ul>
                </div>
              )}
            </div>
          </div>

          {isLightboxOpen && (
            <FocusDialog label="Ảnh sản phẩm" onClose={() => setIsLightboxOpen(false)}>
            <div
              className="pd-lightbox-overlay"
              onClick={() => setIsLightboxOpen(false)}
            >
              <div className="pd-lightbox-header" onClick={(e) => e.stopPropagation()}>
                <div className="pd-lightbox-title">
                  <h3>{product.name}</h3>
                  <span>
                    {currentCaption} • Ảnh {selectedImgIdx + 1} / {totalImages} (Thu phóng: {Math.round(lightboxZoom * 100)}%)
                  </span>
                </div>

                <div className="pd-lightbox-actions">
                  <button
                    type="button"
                    className="pd-lightbox-btn"
                    title="Thu nhỏ (-) hoặc phím -"
                    disabled={lightboxZoom <= 1}
                    onClick={() => setLightboxZoom((z) => Math.max(1, +(z - 0.5).toFixed(1)))}
                  >
                    <ZoomOut size={16} />
                  </button>

                  <button
                    type="button"
                    className="pd-lightbox-btn"
                    title="Phóng to (+) hoặc phím +"
                    disabled={lightboxZoom >= 3}
                    onClick={() => setLightboxZoom((z) => Math.min(3, +(z + 0.5).toFixed(1)))}
                  >
                    <ZoomIn size={16} />
                  </button>

                  <button
                    type="button"
                    className="pd-lightbox-btn"
                    title="Đặt lại kích thước gốc 100% (Phím 0)"
                    onClick={() => setLightboxZoom(1)}
                  >
                    <RefreshCw size={15} />
                  </button>

                  <button
                    type="button"
                    className="pd-lightbox-btn close"
                    title="Đóng (Phím Esc)"
                    onClick={() => setIsLightboxOpen(false)}
                  >
                    <X size={18} />
                  </button>
                </div>
              </div>

              <div
                className="pd-lightbox-body"
                onClick={(e) => {
                  if (e.target === e.currentTarget) {
                    setIsLightboxOpen(false);
                  }
                }}
              >
                {totalImages > 1 && (
                  <button
                    type="button"
                    className="pd-lightbox-nav prev"
                    title="Ảnh trước (Phím ←)"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedImgIdx((prev) => (prev > 0 ? prev - 1 : totalImages - 1));
                    }}
                  >
                    <ChevronLeft size={24} />
                  </button>
                )}

                <div
                  className="pd-lightbox-img-wrap"
                  style={{
                    transform: `scale(${lightboxZoom})`,
                    cursor: lightboxZoom > 1 ? "zoom-out" : "zoom-in",
                  }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setLightboxZoom((z) => (z > 1 ? 1 : 2));
                  }}
                  title="Click để phóng to / thu nhỏ nhanh"
                >
                  <img
                    src={currentHighResImg}
                    alt={`${product.name} - ${currentCaption}`}
                    decoding="async"
                  />
                </div>

                {totalImages > 1 && (
                  <button
                    type="button"
                    className="pd-lightbox-nav next"
                    title="Ảnh tiếp (Phím →)"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedImgIdx((prev) => (prev < totalImages - 1 ? prev + 1 : 0));
                    }}
                  >
                    <ChevronRight size={24} />
                  </button>
                )}
              </div>

              {totalImages > 1 && (
                <div className="pd-lightbox-footer" onClick={(e) => e.stopPropagation()}>
                  {(structuredImages.length > 0
                    ? structuredImages.map((img, idx) => ({
                        key: img.id,
                        url: img.url_320,
                        idx,
                      }))
                    : legacyImages.map((url, idx) => ({
                        key: url,
                        url,
                        idx,
                      }))
                  ).map((item) => (
                    <button
                      key={item.key}
                      type="button"
                      className={`pd-lightbox-thumb ${item.idx === selectedImgIdx ? "active" : ""}`}
                      onClick={() => setSelectedImgIdx(item.idx)}
                      title={GALLERY_LABELS[item.idx] ?? `Góc xem ${item.idx + 1}`}
                    >
                      <img src={item.url} alt={`Ảnh thu nhỏ ${item.idx + 1}`} width={60} height={60} loading="lazy" decoding="async" />
                    </button>
                  ))}
                </div>
              )}
            </div>
            </FocusDialog>
          )}
        </>
      ) : null}

      {relatedProducts.length > 0 ? (
        <div className="related-section">
          <h3>Sản phẩm liên quan</h3>
          <div className="related-grid">
            {relatedProducts.map((p) => (
              <Link key={p.id} to={productPath(p)} className="related-card">
                {p.images?.length || p.image_url ? (
                  <ProductImg
                    images={p.images}
                    fallbackUrl={p.image_url}
                    alt={p.name}
                    width={240}
                    height={160}
                    sizes="240px"
                    loading="lazy"
                  />
                ) : (
                  <div className="thumb-fallback" style={{ height: 100, borderRadius: 0 }}>IMG</div>
                )}
                <div className="related-name">{p.name}</div>
                <div className="related-price">
                  {p.variants.length > 0
                    ? `từ ${formatVnd(Math.min(...p.variants.map((v) => v.price_vnd)))}`
                    : "Liên hệ"}
                </div>
              </Link>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
