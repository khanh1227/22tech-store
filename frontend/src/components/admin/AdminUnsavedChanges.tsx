import { createContext, useCallback, useContext, useEffect, useRef } from "react";

type RegisterDraft = (draft: symbol) => () => void;
export const AdminDraftContext = createContext<RegisterDraft | null>(null);

export function useAdminDraftGuard() {
  const drafts = useRef(new Set<symbol>());
  const register = useCallback<RegisterDraft>((draft) => {
    drafts.current.add(draft);
    return () => { drafts.current.delete(draft); };
  }, []);
  const confirmNavigation = useCallback(() =>
    drafts.current.size === 0 || window.confirm("Bạn có thay đổi chưa lưu. Rời mục này?"), []);

  return { register, confirmNavigation };
}

export function useAdminUnsavedChanges(isDirty: boolean) {
  const register = useContext(AdminDraftContext);
  useEffect(() => {
    if (!isDirty) return;
    const unregister = register?.(Symbol());
    function beforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", beforeUnload);
    return () => {
      unregister?.();
      window.removeEventListener("beforeunload", beforeUnload);
    };
  }, [isDirty, register]);
}
