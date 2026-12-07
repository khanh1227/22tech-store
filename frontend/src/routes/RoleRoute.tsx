import { type ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { hasPermission } from "../lib/permissions";
import type { Role } from "../lib/types";

export function RoleRoute({ roles, permission, children }: { roles: Role[]; permission?: string; children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="page" style={{ padding: "2rem", textAlign: "center" }}>
        Đang tải…
      </div>
    );
  }

  if (!user) {
    const returnUrl = `${location.pathname}${location.search}`;
    return (
      <Navigate
        to={`/login?next=${encodeURIComponent(returnUrl)}`}
        state={{ from: returnUrl }}
        replace
      />
    );
  }

  if (permission ? !hasPermission(user, permission) : !roles.includes(user.role)) {
    return (
      <div className="page" style={{ padding: "2rem" }}>
        <div className="alert alert-error">Bạn không có quyền truy cập trang này.</div>
        <Link className="btn btn-primary" to={user.role === "ADMIN" ? "/admin" : "/"}>
          Về trang chủ
        </Link>
      </div>
    );
  }

  return <>{children}</>;
}
