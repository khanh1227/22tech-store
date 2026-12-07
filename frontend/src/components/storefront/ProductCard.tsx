import { productPath } from "./Seo";
import { Link } from "react-router-dom";
import { formatVnd } from "../../lib/formatters";
import { handleCardTilt, resetCardTilt } from "../../lib/effects";
import { ProductImg } from "../common/ProductImg";
import type { Product } from "../../lib/types";

export function ProductCard({ product }: { product: Product }) {
  const outOfStock =
    product.variants.length > 0 && product.variants.every((v) => (v.available_qty ?? 0) <= 0);
  const totalAvail = product.variants.reduce((s, v) => s + (v.available_qty ?? 0), 0);
  const minPrice =
    product.variants.length > 0 ? Math.min(...product.variants.map((v) => v.price_vnd)) : 0;

  return (
    <Link
      to={productPath(product)}
      className="product-card"
      onMouseMove={handleCardTilt}
      onMouseLeave={resetCardTilt}
    >
      {outOfStock ? (
        <span className="badge-oos">Hết hàng</span>
      ) : totalAvail <= 3 && totalAvail > 0 ? (
        <span className="badge-avail">Còn {totalAvail}</span>
      ) : null}
      {product.images?.length || product.image_url ? (
        <ProductImg
          images={product.images}
          fallbackUrl={product.image_url}
          alt={product.name}
          width={400}
          height={300}
          sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 280px"
          loading="lazy"
        />
      ) : (
        <div className="thumb-fallback">IMG</div>
      )}
      <div className="card-body">
        <div className="product-name">{product.name}</div>
        <div className="product-brand">{product.brand}</div>
        <div className="product-price">
          {minPrice > 0 ? (
            <>
              <span className="from">từ </span>
              {formatVnd(minPrice)}
            </>
          ) : (
            <span className="muted">Liên hệ</span>
          )}
        </div>
      </div>
    </Link>
  );
}
