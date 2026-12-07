import { Link } from "react-router-dom";
import { AlertTriangle, Home, RotateCcw, Search } from "lucide-react";

export function NotFoundPage() {
  return (
    <div className="page" style={{ maxWidth: 540, margin: "3rem auto", textAlign: "center" }}>
      <div className="card" style={{ padding: "2.25rem" }}>
        <div style={{ display: "flex", justifyContent: "center", marginBottom: "0.75rem", color: "var(--muted)" }}>
          <Search size={44} />
        </div>
        <div style={{ fontSize: "2.5rem", fontWeight: 800, lineHeight: 1, marginBottom: "0.5rem" }}>404</div>
        <h1 style={{ margin: "0 0 0.5rem", fontSize: "1.35rem" }}>Không tìm thấy trang</h1>
        <p className="muted" style={{ marginBottom: "1.5rem" }}>
          Đường dẫn bạn truy cập không tồn tại hoặc đã bị thay đổi.
        </p>
        <Link to="/" className="btn btn-primary">
          <Home size={16} /> Về trang chủ
        </Link>
      </div>
    </div>
  );
}

export function ServerErrorPage({
  title = "Lỗi kết nối máy chủ",
  message = "Hệ thống đang bận hoặc không thể kết nối tới máy chủ. Vui lòng thử lại sau ít phút.",
  onRetry,
}: {
  title?: string;
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="page" style={{ maxWidth: 540, margin: "3rem auto", textAlign: "center" }}>
      <div className="card" style={{ padding: "2.25rem" }}>
        <div style={{ display: "flex", justifyContent: "center", marginBottom: "0.75rem", color: "var(--danger)" }}>
          <AlertTriangle size={44} />
        </div>
        <div style={{ fontSize: "2.25rem", fontWeight: 800, lineHeight: 1, marginBottom: "0.5rem" }}>500</div>
        <h1 style={{ margin: "0 0 0.5rem", fontSize: "1.35rem" }}>{title}</h1>
        <p className="muted" style={{ marginBottom: "1.5rem" }}>{message}</p>
        <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center", flexWrap: "wrap" }}>
          {onRetry ? (
            <button type="button" className="btn btn-primary" onClick={onRetry}>
              <RotateCcw size={16} /> Thử lại
            </button>
          ) : (
            <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
              <RotateCcw size={16} /> Tải lại trang
            </button>
          )}
          <Link to="/" className="btn btn-secondary">
            <Home size={16} /> Về trang chủ
          </Link>
        </div>
      </div>
    </div>
  );
}
