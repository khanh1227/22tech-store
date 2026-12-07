"""Application and domain error definitions (transport-agnostic)."""
from __future__ import annotations

from typing import Any, Optional

# Documented business error codes (see docs/05_API_SPEC.md §9).
ERROR_CODES: dict[str, int] = {
    "VALIDATION_ERROR": 422,
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "FEATURE_DISABLED": 403,
    "NOT_FOUND": 404,
    "CONFLICT": 409,
    "INSUFFICIENT_STOCK": 409,
    "INVALID_ORDER_TRANSITION": 409,
    "ORDER_PAYMENT_EXPIRED": 409,
    "PAYMENT_ATTEMPT_PENDING": 409,
    "PAYMENT_NOT_VERIFIED": 409,
    "RECEIPT_ALREADY_CONFIRMED": 409,
    "STOCK_BELOW_RESERVED": 409,
    "LAST_ADMIN": 409,
    "VERSION_CONFLICT": 409,
    "IDEMPOTENCY_KEY_REUSED": 409,
    "IDEMPOTENCY_IN_PROGRESS": 409,
    "ACCOUNT_LOCKED": 403,
    "ACCOUNT_TEMPORARILY_LOCKED": 429,
    "RATE_LIMITED": 429,
    "RESOURCE_NOT_OWNED": 404,
    "GATEWAY_UNAVAILABLE": 502,
    "BAD_REQUEST": 400,
    "TOKEN_EXPIRED": 400,
    "TOKEN_INVALID": 400,
    "PAYLOAD_TOO_LARGE": 413,
    "UNPROCESSABLE": 422,
}


class AppError(Exception):
    """Structured business/domain error translated to JSON at the HTTP boundary."""

    def __init__(
        self,
        code: str,
        message: str,
        http_status: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = http_status if http_status is not None else ERROR_CODES.get(code, 400)
        self.details = details
        self.headers = headers

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload


def business_error(
    code: str,
    message: str,
    http_status: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
) -> AppError:
    """Create a structured AppError matching the API error envelope."""
    return AppError(code=code, message=message, http_status=http_status, details=details, headers=headers)
