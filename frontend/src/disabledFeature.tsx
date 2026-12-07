import { useId, type ReactNode } from "react";

export const COUNTER_DISABLED_MESSAGE = "Chức năng bán tại quầy chưa hỗ trợ trong phiên bản này";
export const FEATURE_DISABLED_NOTE = "Chưa hỗ trợ trong phiên bản này";

export function DisabledFeature({
  children,
  className = "",
  note = FEATURE_DISABLED_NOTE,
  title,
}: {
  children: ReactNode;
  className?: string;
  note?: string;
  title?: string;
}) {
  const id = useId();
  return (
    <div className={`disabled-feature ${className}`} role="group" tabIndex={0}
      aria-disabled="true" aria-describedby={id} title={title}>
      {children}
      <small id={id} className="disabled-feature-note">{note}</small>
    </div>
  );
}
