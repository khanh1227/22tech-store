import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RotateCcw, Home } from "lucide-react";
import { reportClientError } from "../../lib/errorReporting";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
  onReset?: () => void;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    reportClientError({
      message: error?.message || "Lỗi hiển thị React",
      error_code: "REACT_ERROR_BOUNDARY",
      stack: error?.stack ?? null,
      component_stack: info?.componentStack ?? null,
    });
  }

  handleRetry = () => {
    this.setState({ hasError: false, error: null });
    this.props.onReset?.();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="page" style={{ maxWidth: 560, margin: "3rem auto", textAlign: "center" }}>
          <div className="card" style={{ padding: "2rem" }}>
            <div style={{ display: "flex", justifyContent: "center", marginBottom: "1rem", color: "var(--danger)" }}>
              <AlertTriangle size={44} />
            </div>
            <h1 style={{ marginTop: 0, fontSize: "1.35rem" }}>
              {this.props.fallbackTitle ?? "Đã xảy ra sự cố hiển thị"}
            </h1>
            <p className="muted" style={{ marginBottom: "1.5rem" }}>
              Trang gặp lỗi ngoài dự kiến. Bạn có thể thử tải lại phần này hoặc quay về trang chủ.
            </p>
            {this.state.error?.message ? (
              <div className="alert alert-error" style={{ textAlign: "left", marginBottom: "1rem" }}>
                {this.state.error.message}
              </div>
            ) : null}
            <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center", flexWrap: "wrap" }}>
              <button type="button" className="btn btn-primary" onClick={this.handleRetry}>
                <RotateCcw size={16} /> Thử lại
              </button>
              <a className="btn btn-secondary" href="/">
                <Home size={16} /> Về trang chủ
              </a>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
