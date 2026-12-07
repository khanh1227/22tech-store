// Shared UI components + design system helpers
import { Children, cloneElement, isValidElement, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useToast } from "./lib/toast";
import { DisabledFeature } from "./disabledFeature";

// ---------------------------------------------------------------------------
// Card
// ---------------------------------------------------------------------------
export function Card({ children, className = "", ...rest }: React.HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div className={`card ${className}`} {...rest}>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Button variants
// ---------------------------------------------------------------------------
type BtnVariant = "primary" | "secondary" | "danger" | "ghost" | "outline";
interface BtnProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: BtnVariant;
  children: ReactNode;
}
export function Button({ variant = "primary", children, className = "", ...rest }: BtnProps) {
  return <button className={`btn btn-${variant} ${className}`} {...rest}>{children}</button>;
}

export function FocusDialog({ label, onClose, children, alert = false }: {
  label: string;
  onClose: () => void;
  children: ReactNode;
  alert?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog?.showModal) return;
    const previous = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, []);

  return (
    <dialog ref={ref} className="focus-dialog" role={alert ? "alertdialog" : undefined}
      aria-modal="true" aria-label={label} onCancel={(event) => { event.preventDefault(); onClose(); }}>
      {children}
    </dialog>
  );
}

// ---------------------------------------------------------------------------
// Modal (for admin/staff forms, create-address at checkout, etc.)
// ---------------------------------------------------------------------------
export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  wide = false,
}: {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  if (!open) return null;
  return (
    <FocusDialog label={title || "Hộp thoại"} onClose={onClose}>
    <div className="modal-overlay" onClick={onClose}>
      <div
        className={`modal ${wide ? "modal-wide" : ""}`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          {title ? <h3>{title}</h3> : null}
          <button className="modal-close" onClick={onClose} aria-label="Đóng">
            ×
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer ? <div className="modal-footer">{footer}</div> : null}
      </div>
    </div>
    </FocusDialog>
  );
}

// ---------------------------------------------------------------------------
// Drawer (right-side panel for admin variant/spec management)
// ---------------------------------------------------------------------------
export function Drawer({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: ReactNode;
}) {
  if (!open) return null;
  return (
    <FocusDialog label={title || "Bảng chỉnh sửa"} onClose={onClose}>
    <div className="drawer-overlay" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-header">
          {title ? <h3>{title}</h3> : null}
          <button className="modal-close" onClick={onClose} aria-label="Đóng">
            ×
          </button>
        </div>
        <div className="drawer-body">{children}</div>
      </div>
    </div>
    </FocusDialog>
  );
}

// ---------------------------------------------------------------------------
// Alert (error / info / success)
// ---------------------------------------------------------------------------
export function Alert({ kind = "error", children }: { kind?: "error" | "info" | "success" | "warning"; children: ReactNode }) {
  if (children == null || children === "") return null;
  return <div className={`alert alert-${kind}`}>{children}</div>;
}

// ---------------------------------------------------------------------------
// Chip / Badge
// ---------------------------------------------------------------------------
export function Chip({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "accent" | "ok" | "warn" | "danger" }) {
  return <span className={`chip chip-${tone}`}>{children}</span>;
}

// ---------------------------------------------------------------------------
// FormField: label + control + hint
// ---------------------------------------------------------------------------
export function FormField({
  label,
  hint,
  error,
  children,
}: {
  label?: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  const id = useId();
  const fields = Children.toArray(children);
  const control = fields.find(
    (child) => isValidElement(child) && ["input", "select", "textarea"].some((tag) => tag === child.type),
  );
  type ControlProps = { id?: string; "aria-describedby"?: string; "aria-invalid"?: boolean };
  const controlId = isValidElement<ControlProps>(control) ? control.props.id || id : undefined;
  return (
    <div className="form-field">
      {label ? <label className="form-label" htmlFor={controlId}>{label}</label> : null}
      {fields.map((child) =>
        child === control && isValidElement<ControlProps>(child)
          ? cloneElement(child, {
              id: controlId,
              "aria-invalid": error ? true : child.props["aria-invalid"],
              "aria-describedby": [child.props["aria-describedby"], error && id + "-error", hint && id + "-hint"].filter(Boolean).join(" ") || undefined,
            })
          : child,
      )}
      {error ? (
        <div id={id + "-error"} className="form-error" style={{ color: "var(--danger)", fontSize: "0.8rem", marginTop: "0.2rem" }}>
          {error}
        </div>
      ) : null}
      {hint ? <div id={id + "-hint"} className="form-hint">{hint}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// StatTile (for dashboard) — uses <Link> so it stays in the SPA.
// ---------------------------------------------------------------------------
export function StatTile({
  label,
  value,
  tone = "neutral",
  icon,
  to,
}: {
  label: string;
  value: ReactNode;
  tone?: "neutral" | "accent" | "ok" | "warn" | "danger";
  icon?: ReactNode;
  to?: string;
}) {
  const inner = (
    <>
      <div className="stat-tile-icon">{icon}</div>
      <div>
        <div className="stat-tile-value">{value}</div>
        <div className="stat-tile-label">{label}</div>
      </div>
    </>
  );
  if (to) {
    return (
      <Link to={to} className={`stat-tile stat-tile-${tone}`}>
        {inner}
      </Link>
    );
  }
  return <div className={`stat-tile stat-tile-${tone}`}>{inner}</div>;
}

// ---------------------------------------------------------------------------
// SectionHeader (page title + optional action)
// ---------------------------------------------------------------------------
export function SectionHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="section-header">
      <div>
        <h2 className="section-title">{title}</h2>
        {subtitle ? <div className="section-subtitle">{subtitle}</div> : null}
      </div>
      {action ? <div className="section-action">{action}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// PageHeader (with breadcrumb — uses <Link> for SPA nav)
// ---------------------------------------------------------------------------
export function PageHeader({
  title,
  crumbs,
  subtitle,
  action,
}: {
  title?: string;
  crumbs?: { label: string; to?: string }[];
  subtitle?: string;
  action?: ReactNode;
}) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "var(--sp-4)", gap: "var(--sp-3)", flexWrap: "wrap" }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        {crumbs && crumbs.length > 0 ? (
          <nav className="breadcrumbs">
            {crumbs.map((c, i) => (
              <span key={i} className="crumb">
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span>{c.label}</span>}
                {i < crumbs.length - 1 ? <span className="crumb-sep">/</span> : null}
              </span>
            ))}
          </nav>
        ) : null}
        {title ? <h1>{title}</h1> : null}
        {subtitle ? <div className="section-subtitle">{subtitle}</div> : null}
      </div>
      {action ? <div className="section-action">{action}</div> : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Sidebar layout (for staff/admin) — uses <Link> for SPA nav.
// ---------------------------------------------------------------------------
export function SidebarLayout({
  navItems,
  title,
  className,
  confirmNavigation,
  children,
}: {
  navItems: {
    label: string;
    to: string;
    icon: ReactNode;
    active: boolean;
    disabled?: { note: string; title: string };
  }[];
  title: string;
  className?: string;
  confirmNavigation?: () => boolean;
  children: ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(max-width: 768px)").matches
      : false,
  );
  const navId = useId();
  const activeItem = navItems.find((n) => n.active);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(max-width: 768px)");
    const onChange = (event: MediaQueryListEvent) => {
      setIsMobile(event.matches);
      if (!event.matches) setMobileOpen(false);
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  return (
    <div className={className ? `sidebar-layout ${className}` : "sidebar-layout"}>
      <aside className="sidebar">
        <div className="sidebar-header-row">
          <div className="sidebar-brand">{title}</div>
          {isMobile && (
            <button
              type="button"
              className="sidebar-mobile-toggle"
              aria-expanded={mobileOpen}
              aria-controls={navId}
              onClick={() => setMobileOpen((o) => !o)}
            >
              <span>{activeItem?.label ?? "Menu"}</span>
              {mobileOpen ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}
            </button>
          )}
        </div>
        <nav id={navId} className={`sidebar-nav${isMobile && !mobileOpen ? " sidebar-nav-collapsed" : ""}`} aria-label={title}>
          {navItems.map((n) => n.disabled ? (
            <DisabledFeature key={n.to} className="sidebar-link" {...n.disabled}>
              <span className="sidebar-icon">{n.icon}</span>
              <span>{n.label}</span>
            </DisabledFeature>
          ) : (
            <Link key={n.to} to={n.to} aria-current={n.active ? "page" : undefined} className={`sidebar-link ${n.active ? "active" : ""}`}
              onClick={(event) => {
                if (!n.active && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey && confirmNavigation?.() === false) {
                  event.preventDefault();
                  return;
                }
                setMobileOpen(false);
              }}>
              <span className="sidebar-icon">{n.icon}</span>
              <span>{n.label}</span>
            </Link>
          ))}
        </nav>
      </aside>
      <div className="sidebar-main">{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// useCountUp – animate a number from 0 to target (for stat tiles)
// ---------------------------------------------------------------------------
export function useCountUp(target: number, duration = 600): number {
  const [val, setVal] = useState(0);
  const rafRef = useRef(0);
  useEffect(() => {
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      setVal(Math.round(target * t));
      if (t < 1) rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [target, duration]);
  return val;
}

// ---------------------------------------------------------------------------
// confirmDialog – replaces window.confirm with a small inline confirm
// ---------------------------------------------------------------------------
export function useConfirm() {
  const [msg, setMsg] = useState<string | null>(null);
  const confirmRef = useRef<(() => void) | null>(null);
  return {
    request: (text: string, fn: () => void) => {
      confirmRef.current = fn;
      setMsg(text);
    },
    node: msg ? (
      <FocusDialog label={msg} onClose={() => setMsg(null)} alert>
      <div className="confirm-modal">
        <div className="confirm-box">
          <p>{msg}</p>
          <div className="confirm-actions">
            <button className="btn btn-secondary" onClick={() => setMsg(null)}>Hủy</button>
            <button
              className="btn btn-danger"
              onClick={() => {
                confirmRef.current?.();
                setMsg(null);
              }}
            >
              Xác nhận
            </button>
          </div>
        </div>
      </div>
      </FocusDialog>
    ) : null,
  };
}

// `useToast` re-export for convenience in component files.
export { useToast };
