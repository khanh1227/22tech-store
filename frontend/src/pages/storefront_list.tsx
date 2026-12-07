import { useLocation } from "react-router-dom";
import { Seo } from "../components/storefront/Seo";
import { useEffect, useState } from "react";
import { Search, ChevronLeft, ChevronRight } from "lucide-react";
import {
  useCatalogFacetsQuery,
  useCategoriesQuery,
  useProductsQuery,
} from "../api/catalog";
import { useQueryParams } from "../hooks/useQueryParams";
import { useDebounce } from "../hooks/useDebounce";
import { Alert, Button } from "../components";
import { EmptyState } from "./shared";
import { ProductCard } from "../components/storefront/ProductCard";
import type { CatalogSpecFacet, Category } from "../lib/types";

const PRICE_PRESETS = [
  { label: "Dưới 500k", min: "", max: "500000" },
  { label: "500k – 1tr", min: "500000", max: "1000000" },
  { label: "1tr – 3tr", min: "1000000", max: "3000000" },
  { label: "3tr – 10tr", min: "3000000", max: "10000000" },
  { label: "10tr – 30tr", min: "10000000", max: "30000000" },
  { label: "Trên 30tr", min: "30000000", max: "" },
];

export function FacetFilter({
  params,
  setParams,
  categories,
  brands,
  specs,
  selectedCategories,
  selectedBrands,
  selectedSpecs,
  toggleCategory,
  toggleBrand,
  toggleSpec,
  filterText,
  setFilterText,
  sort,
  setSort,
  total,
}: {
  params: Record<string, string>;
  setParams: (patch: Record<string, string | undefined>) => void;
  categories: Category[];
  brands: string[];
  specs: CatalogSpecFacet[];
  selectedCategories: string[];
  selectedBrands: string[];
  selectedSpecs: string[];
  toggleCategory: (id: string) => void;
  toggleBrand: (name: string) => void;
  toggleSpec: (specPair: string) => void;
  filterText: string;
  setFilterText: (s: string) => void;
  sort: string;
  setSort: (s: string) => void;
  total: number;
}) {
  const [customFrom, setCustomFrom] = useState(params.price_from ?? "");
  const [customTo, setCustomTo] = useState(params.price_to ?? "");

  const [catsCollapsed, setCatsCollapsed] = useState(false);
  const [brandsCollapsed, setBrandsCollapsed] = useState(false);
  const [priceCollapsed, setPriceCollapsed] = useState(false);

  const [showAllBrands, setShowAllBrands] = useState(false);
  const [brandSearch, setBrandSearch] = useState("");

  const hasFilter = !!(
    selectedCategories.length > 0 ||
    selectedBrands.length > 0 ||
    selectedSpecs.length > 0 ||
    params.price_from ||
    params.price_to ||
    filterText.trim()
  );

  const filteredBrands = brandSearch.trim()
    ? brands.filter((b) => b.toLowerCase().includes(brandSearch.trim().toLowerCase()))
    : brands;

  const displayedBrands =
    brandSearch.trim() || showAllBrands
      ? filteredBrands
      : filteredBrands.filter((_b, idx) => idx < 8 || selectedBrands.includes(filteredBrands[idx]));

  return (
    <div className="filter-sidebar">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "var(--sp-3)", paddingBottom: "var(--sp-2)", borderBottom: "1px solid var(--border)" }}>
        <span style={{ fontWeight: 700, fontSize: "0.92rem", color: "var(--text)" }}>
          Bộ lọc &amp; Tìm kiếm
        </span>
        <span className="muted" style={{ fontSize: "0.82rem", fontWeight: 600 }}>
          {total} sản phẩm
        </span>
      </div>

      {hasFilter ? (
        <div style={{ marginBottom: "var(--sp-3)" }}>
          <Button
            variant="ghost"
            style={{ width: "100%", fontSize: ".82rem", color: "var(--danger)", padding: ".35rem .5rem" }}
            onClick={() => {
              setFilterText("");
              setCustomFrom("");
              setCustomTo("");
              setParams({
                search: undefined,
                category: undefined,
                brand: undefined,
                spec: undefined,
                price_from: undefined,
                price_to: undefined,
                page: "1",
              });
            }}
          >
            ✕ Xóa tất cả bộ lọc
          </Button>
        </div>
      ) : null}

      <div className="filter-group">
        <div className="filter-section-header">
          <h4>Tìm kiếm</h4>
        </div>
        <div style={{ position: "relative" }}>
          <input
            aria-label="Tìm sản phẩm"
            placeholder="Tìm tên sản phẩm, hãng…"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            style={{
              width: "100%",
              padding: "0.45rem 0.6rem 0.45rem 2rem",
              fontSize: "0.85rem",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border)",
              background: "var(--bg)",
            }}
          />
          <Search
            size={14}
            style={{
              position: "absolute",
              left: "0.6rem",
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--muted)",
            }}
          />
        </div>
      </div>

      <div className="filter-group">
        <div className="filter-section-header">
          <h4>Sắp xếp</h4>
        </div>
        <select
          aria-label="Sắp xếp sản phẩm"
            value={sort}
          onChange={(e) => {
            setSort(e.target.value);
            setParams({ sort: e.target.value });
          }}
          style={{
            width: "100%",
            padding: "0.45rem 0.6rem",
            fontSize: "0.85rem",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border)",
            background: "var(--bg)",
          }}
        >
          <option value="price_asc">Giá tăng dần</option>
          <option value="price_desc">Giá giảm dần</option>
          <option value="name_asc">Tên A-Z</option>
          <option value="created_desc">Mới nhất</option>
        </select>
      </div>

      <div className="filter-group">
        <div className="filter-section-header" onClick={() => setCatsCollapsed(!catsCollapsed)}>
          <h4>
            Danh mục
            {selectedCategories.length > 0 && <span className="f-badge">{selectedCategories.length}</span>}
          </h4>
          <span className="f-toggle-arrow">{catsCollapsed ? "Mở ▾" : "Thu lại ▴"}</span>
        </div>
        {!catsCollapsed && (
          <div>
            {categories.map((c) => {
              const checked = selectedCategories.includes(c.id);
              return (
                <label key={c.id} className="f-option">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleCategory(c.id)}
                  />
                  <span style={{ fontWeight: checked ? 600 : 400 }}>{c.name}</span>
                </label>
              );
            })}
          </div>
        )}
      </div>

      <div className="filter-group">
        <div className="filter-section-header" onClick={() => setBrandsCollapsed(!brandsCollapsed)}>
          <h4>
            Thương hiệu
            {selectedBrands.length > 0 && <span className="f-badge">{selectedBrands.length}</span>}
          </h4>
          <span className="f-toggle-arrow">{brandsCollapsed ? "Mở ▾" : "Thu lại ▴"}</span>
        </div>
        {!brandsCollapsed && (
          <div>
            {brands.length > 8 && (
              <div className="brand-search-box">
                <input
                  aria-label="Tìm hãng"
            placeholder="Tìm nhanh hãng…"
                  value={brandSearch}
                  onChange={(e) => setBrandSearch(e.target.value)}
                />
              </div>
            )}

            {brands.length === 0 ? (
              <div className="muted" style={{ fontSize: ".8rem" }}>Đang tải…</div>
            ) : (
              displayedBrands.map((b) => {
                const checked = selectedBrands.includes(b);
                return (
                  <label key={b} className="f-option">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleBrand(b)}
                    />
                    <span style={{ fontWeight: checked ? 600 : 400 }}>{b}</span>
                  </label>
                );
              })
            )}

            {!brandSearch.trim() && brands.length > 8 && (
              <button
                type="button"
                className="btn-toggle-brands"
                onClick={() => setShowAllBrands(!showAllBrands)}
              >
                {showAllBrands
                  ? "▴ Thu gọn thương hiệu"
                  : `▾ Xem thêm (${brands.length - 8} hãng)`}
              </button>
            )}
          </div>
        )}
      </div>

      <div className="filter-group">
        <div className="filter-section-header" onClick={() => setPriceCollapsed(!priceCollapsed)}>
          <h4>Khoảng giá</h4>
          <span className="f-toggle-arrow">{priceCollapsed ? "Mở ▾" : "Thu lại ▴"}</span>
        </div>
        {!priceCollapsed && (
          <div>
            <div className="price-presets">
              {PRICE_PRESETS.map((pp) => {
                const active =
                  params.price_from === pp.min && (params.price_to ?? "") === pp.max;
                return (
                  <label key={pp.label} className="f-option">
                    <input
                      type="radio"
                      name="pricepreset"
                      checked={active}
                      onChange={() => {
                        if (active) {
                          setParams({ price_from: undefined, price_to: undefined, page: "1" });
                        } else {
                          setParams({ price_from: pp.min, price_to: pp.max, page: "1" });
                        }
                      }}
                      onClick={() => {
                        if (active) {
                          setParams({ price_from: undefined, price_to: undefined, page: "1" });
                        }
                      }}
                    />
                    <span style={{ fontWeight: active ? 600 : 400 }}>{pp.label}</span>
                  </label>
                );
              })}
            </div>
            <div className="price-inputs">
              <input
                aria-label="Giá tối thiểu"
            placeholder="Từ (đ)"
                value={customFrom}
                onChange={(e) => setCustomFrom(e.target.value)}
              />
              <input
                aria-label="Giá tối đa"
            placeholder="Đến (đ)"
                value={customTo}
                onChange={(e) => setCustomTo(e.target.value)}
              />
              <Button
                variant="secondary"
                style={{ padding: ".35rem .55rem", fontSize: ".8rem" }}
                onClick={() =>
                  setParams({
                    price_from: customFrom || undefined,
                    price_to: customTo || undefined,
                    page: "1",
                  })
                }
              >
                Áp
              </Button>
            </div>
          </div>
        )}
      </div>

      {specs.length > 0 && (
        <div className="filter-group">
          <div className="filter-section-header">
            <h4>Thông số kỹ thuật</h4>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            {specs.map((sp) => (
              <div key={sp.code}>
                <div className="muted" style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: "0.35rem" }}>
                  {sp.name}{sp.unit ? ` (${sp.unit})` : ""}
                </div>
                <div className="filter-options-list">
                  {sp.values.map((val) => {
                    const pair = `${sp.code}:${val}`;
                    const checked = selectedSpecs.includes(pair);
                    return (
                      <label key={pair} className="f-option">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSpec(pair)}
                        />
                        <span style={{ fontWeight: checked ? 600 : 400 }}>{val}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function ProductListPage() {
  const { pathname } = useLocation();
  const [params, setParams] = useQueryParams({ page: "1", page_size: "24", sort: "price_asc" });
  const [filterText, setFilterText] = useState(params.search ?? "");
  const [sort, setSort] = useState(params.sort ?? "price_asc");
  const debounced = useDebounce(filterText, 300);

  const selectedCategories = params.category
    ? params.category.split(",").map((s) => s.trim()).filter(Boolean)
    : [];
  const selectedBrands = params.brand
    ? params.brand.split(",").map((s) => s.trim()).filter(Boolean)
    : [];
  const selectedSpecs = params.spec
    ? params.spec.split(",").map((s) => s.trim()).filter(Boolean)
    : [];

  const singleCatId = selectedCategories.length === 1 ? selectedCategories[0] : undefined;
  const { data: categoriesRaw } = useCategoriesQuery();
  const categories = categoriesRaw ?? [];
  const { data: facets } = useCatalogFacetsQuery(singleCatId);

  const brands = facets?.brands ?? [];
  const specs = facets?.specs ?? [];

  function toggleCategory(catId: string) {
    const exists = selectedCategories.includes(catId);
    const next = exists
      ? selectedCategories.filter((id) => id !== catId)
      : [...selectedCategories, catId];
    setParams({
      category: next.length > 0 ? next.join(",") : undefined,
      spec: undefined,
      page: "1",
    });
  }

  function toggleBrand(brandName: string) {
    const exists = selectedBrands.includes(brandName);
    const next = exists
      ? selectedBrands.filter((b) => b !== brandName)
      : [...selectedBrands, brandName];
    setParams({
      brand: next.length > 0 ? next.join(",") : undefined,
      page: "1",
    });
  }

  function toggleSpec(specPair: string) {
    const exists = selectedSpecs.includes(specPair);
    const next = exists
      ? selectedSpecs.filter((s) => s !== specPair)
      : [...selectedSpecs, specPair];
    setParams({
      spec: next.length > 0 ? next.join(",") : undefined,
      page: "1",
    });
  }

  const apiParams: Record<string, string | string[] | undefined> = {
    page: params.page,
    page_size: params.page_size,
    search: params.search || undefined,
    category_id: params.category || undefined,
    brand: params.brand || undefined,
    spec: selectedSpecs.length > 0 ? selectedSpecs : undefined,
    sort: sort || undefined,
    min_price: params.price_from || undefined,
    max_price: params.price_to || undefined,
  };
  const { data, isLoading, error, refetch } = useProductsQuery(apiParams);

  useEffect(() => {
    setParams({ search: debounced.trim() || undefined, page: "1" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const products = data?.items ?? [];
  const total = data?.total ?? 0;

  const hasFilter = !!(
    selectedCategories.length > 0 ||
    selectedBrands.length > 0 ||
    selectedSpecs.length > 0 ||
    params.price_from ||
    params.price_to ||
    filterText.trim()
  );

  return (
    <div className="page storefront-page">
      <Seo title={selectedCategories.length === 1 ? categories.find((category) => category.id === selectedCategories[0])?.name ?? "Sản phẩm" : pathname === "/" ? "Cửa hàng thiết bị công nghệ" : "Sản phẩm"}
        description="Mua laptop, màn hình, linh kiện và phụ kiện chính hãng tại 22Tech."
        path={pathname + (selectedCategories.length === 1 ? "?" + new URLSearchParams({ category: selectedCategories[0] }) : "")} />
      <div className="store-layout">
        <FacetFilter
          params={params}
          setParams={setParams}
          categories={categories}
          brands={brands}
          specs={specs}
          selectedCategories={selectedCategories}
          selectedBrands={selectedBrands}
          selectedSpecs={selectedSpecs}
          toggleCategory={toggleCategory}
          toggleBrand={toggleBrand}
          toggleSpec={toggleSpec}
          filterText={filterText}
          setFilterText={setFilterText}
          sort={sort}
          setSort={setSort}
          total={total}
        />

        <div className="store-products-pane">
          <div className="store-promo-banner">
            <div>
              <h1>Cửa hàng thiết bị công nghệ 22Tech</h1>
              <p>Laptop · Màn hình · Linh kiện · Phụ kiện — chính hãng, giá tốt, giao nhanh toàn quốc.</p>
            </div>
          </div>

          <div className="store-results-header">
            <span className="muted" style={{ fontSize: ".85rem" }}>
              Hiển thị <strong>{products.length}</strong> / <strong>{total}</strong> sản phẩm
            </span>
            {hasFilter && (
              <div className="active-filter-tags" style={{ margin: 0 }}>
                <span className="muted" style={{ fontSize: ".8rem" }}>Đang lọc:</span>
                {filterText.trim() && (
                  <span className="filter-tag-pill">
                    Từ khóa: {filterText.trim()}
                    <button onClick={() => setFilterText("")}>✕</button>
                  </span>
                )}
                {selectedCategories.map((cid) => {
                  const catName = categories.find((c) => c.id === cid)?.name ?? cid;
                  return (
                    <span key={cid} className="filter-tag-pill">
                      {catName}
                      <button onClick={() => toggleCategory(cid)}>✕</button>
                    </span>
                  );
                })}
                {selectedBrands.map((b) => (
                  <span key={b} className="filter-tag-pill">
                    Hãng: {b}
                    <button onClick={() => toggleBrand(b)}>✕</button>
                  </span>
                ))}
                {selectedSpecs.map((s) => (
                  <span key={s} className="filter-tag-pill">
                    {s}
                    <button onClick={() => toggleSpec(s)}>✕</button>
                  </span>
                ))}
                {(params.price_from || params.price_to) && (
                  <span className="filter-tag-pill">
                    Giá: {params.price_from ? `${Number(params.price_from) / 1000}k` : "0"} –{" "}
                    {params.price_to ? `${Number(params.price_to) / 1000}k` : "∞"}
                    <button onClick={() => setParams({ price_from: undefined, price_to: undefined, page: "1" })}>
                      ✕
                    </button>
                  </span>
                )}
                <button
                  type="button"
                  style={{
                    background: "none",
                    border: "none",
                    color: "var(--danger)",
                    fontSize: ".8rem",
                    cursor: "pointer",
                    fontWeight: 600,
                    marginLeft: ".3rem",
                  }}
                  onClick={() => {
                    setFilterText("");
                    setParams({
                      search: undefined,
                      category: undefined,
                      brand: undefined,
                      spec: undefined,
                      price_from: undefined,
                      price_to: undefined,
                      page: "1",
                    });
                  }}
                >
                  Xóa tất cả
                </button>
              </div>
            )}
          </div>

          {isLoading ? (
            <div className="product-grid">
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="skeleton-card">
                  <div className="skeleton sk-img" />
                  <div className="skeleton sk-name" />
                  <div className="skeleton sk-brand" />
                  <div className="skeleton sk-price" />
                </div>
              ))}
            </div>
          ) : null}

          {error ? (
            <Alert kind="error">
              {(error as Error).message}{" "}
              <button
                type="button"
                className="btn btn-ghost"
                style={{ marginLeft: "0.5rem", padding: "0.2rem 0.5rem" }}
                onClick={() => void refetch()}
              >
                Thử lại
              </button>
            </Alert>
          ) : null}

          {!isLoading && !error && products.length === 0 ? (
            <EmptyState text="Không có sản phẩm phù hợp với bộ lọc." icon={<Search size={28} />} />
          ) : null}

          {!isLoading && products.length > 0 ? (
            <div className="product-grid">
              {products.map((p) => (
                <ProductCard key={p.id} product={p} />
              ))}
            </div>
          ) : null}

          {total > 24 ? (
            <div className="pagination" style={{ marginTop: "var(--sp-5)" }}>
              <Button
                variant="secondary"
                disabled={Number(params.page) <= 1}
                onClick={() => setParams({ page: String(Number(params.page) - 1) })}
              >
                <ChevronLeft size={14} /> Trước
              </Button>
              <span className="page-info">
                Trang {params.page} / {Math.ceil(total / 24)}
              </span>
              <Button
                variant="secondary"
                disabled={Number(params.page) * 24 >= total}
                onClick={() => setParams({ page: String(Number(params.page) + 1) })}
              >
                Sau <ChevronRight size={14} />
              </Button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
