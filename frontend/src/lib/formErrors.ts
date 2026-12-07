import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import { ApiClientError } from "./api";
import type { ApiErrorDetail } from "./types";

/**
 * Map backend 422 validation error details (`loc: ["body", "field"]`) onto react-hook-form fields.
 * Returns a human-readable error message for display in an Alert or toast.
 */
export function applyServerFieldErrors<T extends FieldValues>(
  error: unknown,
  setError?: UseFormSetError<T>,
  allowedFields?: readonly string[],
): string {
  if (!(error instanceof ApiClientError)) {
    return (error as Error)?.message || "Đã xảy ra lỗi không xác định.";
  }

  if (error.status === 422 && Array.isArray(error.details) && setError) {
    let mapped = false;
    for (const rawItem of error.details) {
      const item = rawItem as ApiErrorDetail;
      const loc = item?.loc;
      const msg = item?.msg;
      if (!Array.isArray(loc) || !msg) continue;
      const candidate = String(loc[loc.length - 1] ?? "");
      if (!candidate) continue;
      if (!allowedFields || allowedFields.includes(candidate)) {
        setError(candidate as Path<T>, { type: "server", message: msg });
        mapped = true;
      }
    }
    if (mapped) {
      return error.message || "Vui lòng kiểm tra lại các trường bị lỗi.";
    }
  }

  return error.message;
}
