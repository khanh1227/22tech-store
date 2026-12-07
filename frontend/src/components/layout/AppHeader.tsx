import { productPath } from "../storefront/Seo";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Search,
  ShoppingCart,
  Package,
  MapPin,
  LogOut,
  Layers,
  Shield,
  User,
  ExternalLink,
  Sun,
  Moon,
} from "lucide-react";
import { useAuth } from "../../lib/auth";
import { useCart } from "../../lib/cart";
import { useTheme } from "../../lib/theme";
import { useProductSuggestionsQuery } from "../../api/catalog";
import { useDebounce } from "../../hooks/useDebounce";
import { TorusMark } from "../common/TorusMark";
import { ProductImg } from "../common/ProductImg";

export default function AppHeader() {
  const { user, logout } = useAuth();
  const { count } = useCart();
  const { resolvedTheme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const inWorkspace = pathname.startsWith("/admin") || pathname.startsWith("/staff");

  const [bump, setBump] = useState(false);
  const prevCount = useRef(count);

  useEffect(() => {
    if (count > prevCount.current) {
      setBump(true);
      const timer = setTimeout(() => setBump(false), 500);
      prevCount.current = count;
      return () => clearTimeout(timer);
    }
    prevCount.current = count;
  }, [count]);

  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const debounce = useDebounce(q, 250);
  const boxRef = useRef<HTMLDivElement>(null);

  const { data: suggestionData } = useProductSuggestionsQuery(debounce);
  const suggestions = debounce.trim() ? (suggestionData?.items ?? []) : [];

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
        setOpen(false);
      }
    }
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);

  function goSearch() {
    navigate(q.trim() ? `/?search=${encodeURIComponent(q.trim())}` : "/");
    setOpen(false);
  }

  const iconStyle: CSSProperties = {
    position: "absolute",
    left: 12,
    top: "50%",
    transform: "translateY(-50%)",
    color: "var(--muted)",
  };

  const homeTo = user?.role === "ADMIN" ? "/admin" : user?.role === "STAFF" ? "/staff" : "/";

  return (
    <header className="app-header" ref={boxRef}>
      <Link to={homeTo} className="brand brand-interactive">
        <TorusMark size={36} /> 22Tech
      </Link>

      {!inWorkspace ? (
        <div className="header-search" style={{ margin: "0 auto" }}>
          <Search size={16} style={iconStyle} />
          <input
            aria-label="Tìm trên cửa hàng"
            style={{ paddingLeft: 32 }}
            placeholder="Tìm sản phẩm, hãng…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOpen(true);
            }}
            onFocus={() => q && setOpen(true)}
            onKeyDown={(e) => e.key === "Enter" && goSearch()}
          />
          {open && suggestions.length > 0 ? (
            <div className="search-suggest">
              {suggestions.map((p) => (
                <Link key={p.id} to={productPath(p)} onClick={() => setOpen(false)}>
                  {p.images?.length || p.image_url ? (
                    <ProductImg
                      images={p.images}
                      fallbackUrl={p.image_url}
                      alt=""
                      width={40}
                      height={40}
                      sizes="40px"
                    />
                  ) : null}
                  <div>
                    <div className="ss-name">{p.name}</div>
                    <div className="ss-brand">{p.brand}</div>
                  </div>
                </Link>
              ))}
            </div>
          ) : null}
        </div>
      ) : (
        <div style={{ marginLeft: "auto" }} />
      )}

      <nav className="header-nav" aria-label="Điều hướng cửa hàng">
        {inWorkspace ? (
          <Link to="/" className="muted" style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", fontSize: "0.85rem" }}>
            <ExternalLink size={15} /> Xem cửa hàng
          </Link>
        ) : null}
        <button
          type="button"
          className="theme-toggle-btn"
          onClick={(e) => toggleTheme(e)}
          title={resolvedTheme === "dark" ? "Chuyển sang giao diện Sáng" : "Chuyển sang giao diện Tối"}
          aria-label="Đổi giao diện Sáng / Tối"
        >
          {resolvedTheme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
        </button>

        {!inWorkspace ? (
          <Link to="/cart" id="header-cart-btn" className={`cart-btn ${bump ? "bump" : ""}`} title="Giỏ hàng">
            <ShoppingCart size={20} />
            {count > 0 ? <span className={`cart-badge ${bump ? "bump" : ""}`}>{count}</span> : null}
          </Link>
        ) : null}

        {user ? (
          <div className="account-menu">
            <button onClick={() => setMenuOpen((o) => !o)} title="Tài khoản" aria-expanded={menuOpen}>
              <User size={20} />
            </button>
            {menuOpen ? (
              <div className="am-panel">
                <div style={{ padding: ".4rem .6rem", fontSize: ".8rem", color: "var(--muted)" }}>
                  {user.full_name}
                  <br />
                  {user.email}
                </div>
                <Link to="/account" onClick={() => setMenuOpen(false)}><User size={14} /> Hồ sơ</Link>
                {user.role !== "ADMIN" && user.role !== "STAFF" ? (
                  <>
                    <Link to="/account/addresses" onClick={() => setMenuOpen(false)}><MapPin size={14} /> Địa chỉ</Link>
                    <Link to="/orders" onClick={() => setMenuOpen(false)}><Package size={14} /> Đơn của tôi</Link>
                  </>
                ) : null}
                {user.role === "STAFF" || user.role === "ADMIN" ? (
                  <Link to="/staff" onClick={() => setMenuOpen(false)}><Layers size={14} /> Nhân viên</Link>
                ) : null}
                {user.role === "ADMIN" ? <Link to="/admin" onClick={() => setMenuOpen(false)}><Shield size={14} /> Quản trị</Link> : null}
                <button
                  onClick={() => {
                    logout();
                    setMenuOpen(false);
                    navigate("/");
                  }}
                >
                  <LogOut size={14} /> Thoát
                </button>
              </div>
            ) : null}
          </div>
        ) : (
          <Link to="/login" aria-label="Đăng nhập" title="Đăng nhập" style={{ display: "inline-flex", alignItems: "center", gap: ".35rem" }}>
            <User size={20} />
          </Link>
        )}
      </nav>
    </header>
  );
}
