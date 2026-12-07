import { API_BASE, newRequestId } from "./api";
import type { ClientErrorPayload } from "./types";

const recentlyReported = new Set<string>();

function sanitizePathOnly(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl, window.location.origin);
    return parsed.pathname.slice(0, 500);
  } catch {
    return "/";
  }
}

export function reportClientError(
  payload: Partial<ClientErrorPayload> & { message: string },
  token?: string | null,
): void {
  if (typeof window === "undefined" || typeof fetch !== "function") return;
  const dedupKey = `${payload.error_code ?? "CLIENT_ERROR"}:${payload.message.slice(0, 120)}`;
  if (recentlyReported.has(dedupKey)) return;
  recentlyReported.add(dedupKey);
  window.setTimeout(() => recentlyReported.delete(dedupKey), 15_000);

  const safeBody: ClientErrorPayload = {
    message: payload.message.slice(0, 2000),
    url: payload.url ? sanitizePathOnly(payload.url) : sanitizePathOnly(window.location.href),
    error_code: (payload.error_code ?? "CLIENT_ERROR").slice(0, 64),
    level: payload.level ?? "ERROR",
    stack: payload.stack ? payload.stack.slice(0, 4000) : null,
    component_stack: payload.component_stack ? payload.component_stack.slice(0, 2000) : null,
    release: payload.release ?? null,
  };

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Request-ID": newRequestId(),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  void fetch(`${API_BASE}/client-errors`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(safeBody),
  }).catch(() => {
    /* Never throw from error reporting */
  });
}
