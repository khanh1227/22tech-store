import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/**
 * URL-synced query params. Returns the current params plus a setter that
 * persists changes to the address bar (supports Back/Forward + shareable links).
 */
export function useQueryParams(
  defaults: Record<string, string> = {},
): [Record<string, string>, (patch: Record<string, string | undefined>) => void] {
  const [searchParams, setSearchParams] = useSearchParams();

  const params = Object.fromEntries(searchParams.entries()) as Record<string, string>;
  for (const [k, v] of Object.entries(defaults)) {
    if (params[k] === undefined) params[k] = v;
  }

  const setParams = useCallback(
    (patch: Record<string, string | undefined>) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(patch)) {
            if (v === undefined || v === "") next.delete(k);
            else next.set(k, v);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  return [params, setParams];
}
