import { useParams } from "react-router-dom";

export function Spinner() {
  return <div className="spinner" role="status" aria-label="Đang tải" />;
}

export function EmptyState({
  text,
  icon,
  children,
}: {
  text: string;
  icon?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <div className="empty-state">
      {icon ? <div className="empty-state-icon" aria-hidden="true">{icon}</div> : null}
      {text}
      {children}
    </div>
  );
}

export function usePathParam(name: string): string {
  const params = useParams();
  return (params as Record<string, string>)[name] ?? "";
}
