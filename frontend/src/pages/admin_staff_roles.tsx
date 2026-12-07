import { Link } from "react-router-dom";
import { Users } from "lucide-react";
import { useAdminRolesQuery } from "../api/admin";
import { useFeatures } from "../api/features";
import { Alert, Card, Chip, PageHeader } from "../components";
import { Spinner } from "./shared";

export default function StaffRolesPage() {
  const { data, isLoading, error } = useAdminRolesQuery();
  const { data: features } = useFeatures();
  const descriptions = new Map(data?.permissions.map(({ code, description }) => [code, description]));
  return (
    <div className="page" style={{ padding: "var(--sp-5)" }}>
      <PageHeader
        title="Vai trò nhân viên"
        crumbs={[{ label: "Admin", to: "/admin" }, { label: "Vai trò nhân viên" }]}
        action={
          <Link to="/admin/users?role=STAFF" className="btn btn-secondary">
            <Users size={15} /> Gán vai trò cho nhân viên
          </Link>
        }
      />
      <p className="muted" style={{ marginBottom: "var(--sp-4)" }}>
        Nhân viên chưa được gán vai trò có quyền của quản lý cửa hàng. Quản trị viên có toàn quyền.
      </p>
      {isLoading && <Spinner />}
      {error && <Alert>{error.message}</Alert>}
      <div className="stack">
        {data?.roles.map((role) => (
          <Card key={role.id}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.5rem" }}>
              <h2 style={{ margin: 0 }}>
                {role.name}{" "}
                {role.code === "CASHIER" && features?.counter_sale === false && (
                  <small className="muted">(chức năng quầy đang tắt)</small>
                )}
              </h2>
              <Chip tone="accent">{role.permissions.length} quyền</Chip>
            </div>
            <ul>
              {role.permissions.map((code) => (
                <li key={code}>{descriptions.get(code) ?? code}</li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </div>
  );
}
