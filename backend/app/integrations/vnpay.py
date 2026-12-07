"""Payment sandbox gateway adapter: VNPAY PAY v2.1.0 + QueryDR + local test simulator.

Design notes (docs/03 §4, docs/08):
- `VNPAYGateway` implements VNPAY PAY v2.1.0 redirect signing (HMAC-SHA512),
  IPN signature verification, and QueryDR transaction status polling.
- `SimulatedGateway` is strictly restricted to development/test when
  `PAYMENT_SIMULATOR_ENABLED=true`.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import hmac
from typing import Any, Optional, Protocol, Union
import unicodedata
import urllib.parse
import uuid
from zoneinfo import ZoneInfo

import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import ensure_utc, utcnow

_SIMULATOR_ALLOWED_ENVS = frozenset({"development", "test"})
_VNPAY_VERSION = "2.1.0"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# VNPAY QueryDR `vnp_TransactionStatus` mapping (when `vnp_ResponseCode == "00"`):
# - "00": Giao dịch thanh toán thành công -> "SUCCESS"
# - "01": Giao dịch chưa hoàn tất -> "PENDING"
# - "02": Giao dịch bị lỗi -> "FAILED"
# - "04": Giao dịch đảo (khách đã bị trừ tiền tại NH nhưng GD chưa thành công ở VNPAY) -> "PENDING" (requires_review)
# - "05": VNPAY đang xử lý giao dịch hoàn tiền -> "PENDING"
# - "06": VNPAY đã gửi yêu cầu hoàn tiền sang NH -> "PENDING"
# - "07": Giao dịch bị nghi ngờ gian lận -> "PENDING" (requires_review)
# - "09": Giao dịch hoàn trả bị từ chối -> "FAILED"
VNPAY_QUERYDR_STATUS_MAP: dict[str, str] = {
    "00": "SUCCESS",
    "01": "PENDING",
    "02": "FAILED",
    "04": "PENDING",
    "05": "PENDING",
    "06": "PENDING",
    "07": "PENDING",
    "09": "FAILED",
}


def format_vn_datetime(dt: Optional[datetime] = None) -> str:
    """Format a datetime as yyyyMMddHHmmss in Asia/Ho_Chi_Minh (GMT+7)."""
    base = ensure_utc(dt) or utcnow()
    return base.astimezone(VN_TZ).strftime("%Y%m%d%H%M%S")


def to_ascii(text: str) -> str:
    """Strip Vietnamese diacritics and non-ASCII characters for VNPAY OrderInfo."""
    normalized = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    return normalized.encode("ascii", "ignore").decode("ascii")


class GatewayConfigurationError(AppError, RuntimeError):
    """Raised when no payment gateway is validly configured for the environment."""

    def __init__(self, message: str) -> None:
        AppError.__init__(self, code="GATEWAY_NOT_CONFIGURED", message=message, http_status=503)


class Gateway(Protocol):
    """Abstract payment gateway protocol."""

    def create_payment_url(
        self,
        *,
        order: Any,
        payment: Any,
        attempt: Any,
        amount_vnd: int,
        client_ip: str = "127.0.0.1",
    ) -> str: ...

    def verify_ipn(self, params: dict[str, str]) -> bool: ...

    def check_gateway_attempt(self, attempt: Any) -> Optional[str]:
        """Return 'PENDING'|'SUCCESS'|'FAILED' or None if unknown/unreachable."""
        ...


class VNPAYGateway:
    """VNPAY PAY v2.1.0 adapter (docs/08)."""

    def __init__(self, settings: Any = None) -> None:
        self._settings = settings or get_settings()
        self.last_querydr_event: Optional[dict[str, Any]] = None

    @staticmethod
    def _canonical_query(data: dict[str, Any], *, keep_empty: bool = False) -> str:
        filtered = {
            k: "" if v is None else str(v)
            for k, v in data.items()
            if k not in ("vnp_SecureHash", "vnp_SecureHashType")
            and v is not None
            and (keep_empty or v != "")
        }
        params = sorted(filtered.items(), key=lambda kv: kv[0])
        return urllib.parse.urlencode(params, quote_via=urllib.parse.quote_plus)

    def build_payment_query(
        self,
        *,
        order: Any,
        payment: Any,
        attempt: Any,
        amount_vnd: int,
        client_ip: str = "127.0.0.1",
        now: Optional[datetime] = None,
    ) -> dict[str, str]:
        s = self._settings
        current = ensure_utc(now) or utcnow()
        create_dt = getattr(attempt, "create_date_gmt7", None) or format_vn_datetime(current)
        max_expire = current + timedelta(minutes=15)
        deadline = ensure_utc(getattr(order, "payment_deadline_at", None))
        expire_dt = min(deadline, max_expire) if deadline is not None else max_expire

        query: dict[str, str] = {
            "vnp_Version": _VNPAY_VERSION,
            "vnp_Command": "pay",
            "vnp_TmnCode": s.VNPAY_TMN_CODE or "",
            "vnp_Amount": str(int(amount_vnd) * 100),
            "vnp_CurrCode": "VND",
            "vnp_TxnRef": attempt.merchant_txn_ref,
            "vnp_OrderInfo": to_ascii(f"Thanh toan don hang {order.order_code}").replace("-", " "),
            "vnp_OrderType": "other",
            "vnp_Locale": s.VNPAY_LOCALE,
            "vnp_ReturnUrl": f"{s.BACKEND_PUBLIC_BASE_URL}/api/v1/payments/vnpay/return",
            "vnp_IpAddr": "127.0.0.1" if client_ip in ("", "::1") else client_ip,
            "vnp_CreateDate": create_dt,
            "vnp_ExpireDate": format_vn_datetime(expire_dt),
        }
        if s.VNPAY_BANK_CODE and s.VNPAY_BANK_CODE.strip():
            query["vnp_BankCode"] = s.VNPAY_BANK_CODE.strip()
        return query

    def sign(self, query: dict[str, str], secret: str, *, keep_empty: bool = False) -> str:
        return hmac.new(
            secret.encode("utf-8"),
            self._canonical_query(query, keep_empty=keep_empty).encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()

    def create_payment_url(
        self,
        *,
        order: Any,
        payment: Any,
        attempt: Any,
        amount_vnd: int,
        client_ip: str = "127.0.0.1",
    ) -> str:
        s = self._settings
        if not s.VNPAY_HASH_SECRET:
            raise ValueError("VNPAY_HASH_SECRET is not configured")
        query = self.build_payment_query(
            order=order,
            payment=payment,
            attempt=attempt,
            amount_vnd=amount_vnd,
            client_ip=client_ip,
        )
        query["vnp_SecureHash"] = self.sign(query, s.VNPAY_HASH_SECRET, keep_empty=False)
        encoded = urllib.parse.urlencode(query, quote_via=urllib.parse.quote_plus)
        return f"{s.VNPAY_PAYMENT_URL}?{encoded}"

    def verify_ipn(self, params: dict[str, str]) -> bool:
        s = self._settings
        received_hash = (params.get("vnp_SecureHash") or "").strip()
        if not received_hash or not s.VNPAY_HASH_SECRET:
            return False
        # VNPAY reference implementation hashes all received vnp_* params as-is, including empty strings.
        vnp_params = {k: v for k, v in params.items() if k.startswith("vnp_")}
        expected = self.sign(vnp_params, s.VNPAY_HASH_SECRET, keep_empty=True)
        return hmac.compare_digest(expected.lower(), received_hash.lower())

    @staticmethod
    def sign_querydr(
        *,
        request_id: str,
        version: str,
        command: str,
        tmn_code: str,
        txn_ref: str,
        transaction_date: str,
        create_date: str,
        ip_addr: str,
        order_info: str,
        secret: str,
    ) -> str:
        raw = "|".join(
            [
                request_id,
                version,
                command,
                tmn_code,
                txn_ref,
                transaction_date,
                create_date,
                ip_addr,
                order_info,
            ]
        )
        return hmac.new(secret.encode("utf-8"), raw.encode("utf-8"), hashlib.sha512).hexdigest()

    @staticmethod
    def verify_querydr_response(data: dict[str, Any], secret: str) -> bool:
        """Verify QueryDR response HMAC-SHA512; fails closed when vnp_SecureHash is missing or invalid."""
        received = str(data.get("vnp_SecureHash") or "").strip()
        if not received:
            return False
        fields = [
            str(data.get("vnp_ResponseId") or ""),
            str(data.get("vnp_Command") or ""),
            str(data.get("vnp_ResponseCode") or ""),
            str(data.get("vnp_Message") or ""),
            str(data.get("vnp_TmnCode") or ""),
            str(data.get("vnp_TxnRef") or ""),
            str(data.get("vnp_Amount") or ""),
            str(data.get("vnp_BankCode") or ""),
            str(data.get("vnp_PayDate") or ""),
            str(data.get("vnp_TransactionNo") or ""),
            str(data.get("vnp_TransactionType") or ""),
            str(data.get("vnp_TransactionStatus") or ""),
            str(data.get("vnp_OrderInfo") or ""),
            str(data.get("vnp_PromotionCode") or ""),
            str(data.get("vnp_PromotionAmount") or ""),
        ]
        raw = "|".join(fields)
        expected = hmac.new(secret.encode("utf-8"), raw.encode("utf-8"), hashlib.sha512).hexdigest()
        return hmac.compare_digest(expected.lower(), received.lower())

    def check_gateway_attempt(self, attempt: Union[Any, str]) -> Optional[str]:
        """Poll VNPAY QueryDR API for a PaymentAttempt (or txn_ref)."""
        s = self._settings
        self.last_querydr_event = None
        if not s.VNPAY_TMN_CODE or not s.VNPAY_HASH_SECRET:
            return None

        if isinstance(attempt, str):
            txn_ref = attempt
            txn_date = format_vn_datetime()
        else:
            txn_ref = attempt.merchant_txn_ref
            txn_date = getattr(attempt, "create_date_gmt7", None) or format_vn_datetime(
                getattr(attempt, "created_at", None)
            )

        request_id = uuid.uuid4().hex
        create_date = format_vn_datetime()
        ip_addr = "127.0.0.1"
        order_info = f"QueryDR {txn_ref}"
        signature = self.sign_querydr(
            request_id=request_id,
            version=_VNPAY_VERSION,
            command="querydr",
            tmn_code=s.VNPAY_TMN_CODE,
            txn_ref=txn_ref,
            transaction_date=txn_date,
            create_date=create_date,
            ip_addr=ip_addr,
            order_info=order_info,
            secret=s.VNPAY_HASH_SECRET,
        )
        payload = {
            "vnp_RequestId": request_id,
            "vnp_Version": _VNPAY_VERSION,
            "vnp_Command": "querydr",
            "vnp_TmnCode": s.VNPAY_TMN_CODE,
            "vnp_TxnRef": txn_ref,
            "vnp_OrderInfo": order_info,
            "vnp_TransactionDate": txn_date,
            "vnp_CreateDate": create_date,
            "vnp_IpAddr": ip_addr,
            "vnp_SecureHash": signature,
        }

        try:
            resp = httpx.post(s.VNPAY_API_URL, json=payload, timeout=10.0)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError):
            self.last_querydr_event = {
                "txn_ref": txn_ref,
                "provider_txn_id": None,
                "response_code": None,
                "transaction_status": None,
                "payload": {"request_id": request_id, "error": "network_or_timeout"},
                "signature_valid": False,
            }
            return None

        if not isinstance(data, dict):
            return None

        sig_valid = self.verify_querydr_response(data, s.VNPAY_HASH_SECRET)
        resp_code = str(data.get("vnp_ResponseCode") or "")
        txn_status = str(data.get("vnp_TransactionStatus") or "")
        self.last_querydr_event = {
            "txn_ref": txn_ref,
            "provider_txn_id": data.get("vnp_TransactionNo"),
            "response_code": resp_code or None,
            "transaction_status": txn_status or None,
            "payload": data,
            "signature_valid": sig_valid,
        }
        if not sig_valid:
            return None
        if resp_code == "00":
            return VNPAY_QUERYDR_STATUS_MAP.get(txn_status)
        if resp_code == "91":
            return "FAILED"
        return None


class SimulatedGateway:
    """In-process simulator for dev/tests only (docs/08 §5: not real sandbox)."""

    attempt_provider = "SIMULATED_VNPAY"

    def __init__(self, secret: Optional[str] = None) -> None:
        self._responses: dict[str, str] = {}
        self.forced_unavailable: bool = False
        self._secret = secret
        self.last_querydr_event: Optional[dict[str, Any]] = None

    def inject_response(self, attempt_ref: str, status: str) -> None:
        self._responses[attempt_ref] = status

    def create_payment_url(
        self,
        *,
        order: Any,
        payment: Any,
        attempt: Any,
        amount_vnd: int,
        client_ip: str = "127.0.0.1",
    ) -> str:
        s = get_settings()
        params = {
            "order": order.id,
            "attempt": attempt.id,
        }
        return f"{s.FRONTEND_BASE_URL}/simulated-vnpay?{urllib.parse.urlencode(params)}"

    def signed_result(self, attempt: Any, outcome: str) -> dict[str, str]:
        secret = self._secret or get_settings().PAYMENT_SIMULATOR_SECRET
        if not secret:
            raise GatewayConfigurationError("Payment simulator requires a dedicated secret.")
        code = "00" if outcome == "SUCCESS" else "24" if outcome == "CANCELLED" else "99"
        params = {
            "vnp_TxnRef": attempt.merchant_txn_ref,
            "vnp_Amount": str(attempt.amount_vnd * 100),
            "vnp_ResponseCode": code,
            "vnp_TransactionStatus": code,
            "vnp_TransactionNo": f"SIM-{attempt.id}",
        }
        params["vnp_SecureHash"] = self.sign(params, secret)
        return params

    @staticmethod
    def _canonical_payload(params: dict[str, str]) -> str:
        filtered = {
            k: str(v)
            for k, v in params.items()
            if k not in ("vnp_SecureHash", "vnp_SecureHashType", "sim_checksum_ok") and v not in (None, "")
        }
        return urllib.parse.urlencode(
            sorted(filtered.items(), key=lambda kv: kv[0]),
            quote_via=urllib.parse.quote_plus,
        )

    @classmethod
    def sign(cls, params: dict[str, str], secret: str) -> str:
        return hmac.new(
            secret.encode("utf-8"),
            cls._canonical_payload(params).encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()

    def verify_ipn(self, params: dict[str, str]) -> bool:
        s = get_settings()
        if s.APP_ENV.strip().lower() not in _SIMULATOR_ALLOWED_ENVS or not s.PAYMENT_SIMULATOR_ENABLED:
            return False
        secret = self._secret or s.PAYMENT_SIMULATOR_SECRET
        if not secret:
            return False
        if params.get("sim_checksum_ok") == "0":
            return False
        received_hash = params.get("vnp_SecureHash") or ""
        if not received_hash:
            return False
        expected = self.sign(params, secret)
        return hmac.compare_digest(expected.lower(), received_hash.lower())

    def check_gateway_attempt(self, attempt: Union[Any, str]) -> Optional[str]:
        ref = attempt.merchant_txn_ref if hasattr(attempt, "merchant_txn_ref") else str(attempt)
        self.last_querydr_event = None
        if self.forced_unavailable:
            return None
        result = self._responses.get(ref)
        if result is None and getattr(attempt, "provider", None) == self.attempt_provider:
            # Successful simulated payments have already been persisted via the signed callback.
            result = "FAILED"
        self.last_querydr_event = {
            "txn_ref": ref,
            "provider_txn_id": None,
            "response_code": "00" if result else None,
            "transaction_status": result,
            "payload": {"simulated": True, "txn_ref": ref, "status": result},
            "signature_valid": result is not None,
        }
        return result


def _has_real_credentials(tmn_code: Optional[str], hash_secret: Optional[str]) -> bool:
    if not tmn_code or not hash_secret:
        return False
    return not (tmn_code.startswith("YOUR_") or hash_secret.startswith("YOUR_"))


def get_gateway() -> Gateway:
    """Return the configured payment gateway (VNPAY if configured, else Simulated in dev/test with flag)."""
    s = get_settings()
    if _has_real_credentials(s.VNPAY_TMN_CODE, s.VNPAY_HASH_SECRET):
        return VNPAYGateway()
    env = s.APP_ENV.strip().lower()
    if env in _SIMULATOR_ALLOWED_ENVS and s.PAYMENT_SIMULATOR_ENABLED:
        return SimulatedGateway()
    raise GatewayConfigurationError(
        "Payment gateway is not configured: set real VNPAY credentials or enable "
        "PAYMENT_SIMULATOR_ENABLED=true in development/test only."
    )
