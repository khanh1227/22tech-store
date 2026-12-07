"""Claim-first Idempotency-Key protocol helpers."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import hashlib
import json
from typing import Any, Callable, Optional, TypeVar

from fastapi import Response

from app.core.errors import AppError, business_error
from app.core.time import ensure_utc, utcnow
from app.models import IdempotencyKey
from app.repositories.interfaces import UnitOfWorkProtocol

_IDEMPOTENCY_TTL_HOURS = 24
_STALE_CLAIM_SECONDS = 60

T = TypeVar("T")


@dataclass(frozen=True)
class ClaimResult:
    claimed: bool
    replay_status: Optional[int] = None
    replay_body: Optional[str] = None


def validate_idempotency_key(raw_key: Optional[str]) -> Optional[str]:
    if raw_key is None:
        return None
    key = raw_key.strip()
    if not key:
        return None
    if len(key) < 8 or len(key) > 128:
        raise business_error(
            "VALIDATION_ERROR",
            "Header Idempotency-Key phải dài từ 8 đến 128 ký tự",
            422,
        )
    return key


def compute_request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def claim(
    uow: UnitOfWorkProtocol,
    user_id: str,
    key: str,
    request_hash: str,
) -> ClaimResult:
    """Claim an idempotency key before executing business work.

    Inserts an IN_PROGRESS row (response_status=0) and commits immediately.
    On conflict, inspects existing row:
      - expired (>=24h): take over and commit
      - different request_hash: 409 IDEMPOTENCY_KEY_REUSED
      - response_status == 0 and age < 60s: 409 IDEMPOTENCY_IN_PROGRESS (Retry-After: 2)
      - response_status == 0 and age >= 60s: stale abandoned claim, take over and commit
      - completed (response_status != 0): return stored response for replay
    """
    now = utcnow()
    expires = now + timedelta(hours=_IDEMPOTENCY_TTL_HOURS)
    record = IdempotencyKey(
        user_id=user_id,
        key=key,
        request_hash=request_hash,
        response_status=0,
        response_body="",
        created_at=now,
        expires_at=expires,
    )
    if uow.idempotency_keys.try_insert_claim(record):
        return ClaimResult(claimed=True)

    existing = uow.idempotency_keys.get_with_lock(user_id, key)
    if existing is None:
        # Concurrent cleanup just deleted a failed claim; retry insert once.
        retry_record = IdempotencyKey(
            user_id=user_id,
            key=key,
            request_hash=request_hash,
            response_status=0,
            response_body="",
            created_at=now,
            expires_at=expires,
        )
        if uow.idempotency_keys.try_insert_claim(retry_record):
            return ClaimResult(claimed=True)
        existing = uow.idempotency_keys.get_with_lock(user_id, key)
        if existing is None:
            raise business_error(
                "IDEMPOTENCY_IN_PROGRESS",
                "Yêu cầu trùng Idempotency-Key đang được xử lý, vui lòng thử lại",
                409,
                headers={"Retry-After": "2"},
            )

    if ensure_utc(existing.expires_at) <= now:
        existing.request_hash = request_hash
        existing.response_status = 0
        existing.response_body = ""
        existing.created_at = now
        existing.expires_at = expires
        uow.commit()
        return ClaimResult(claimed=True)

    if existing.request_hash != request_hash:
        uow.rollback()
        raise business_error(
            "IDEMPOTENCY_KEY_REUSED",
            "Idempotency-Key đã được sử dụng cho yêu cầu khác",
            409,
        )

    if existing.response_status == 0:
        created = ensure_utc(existing.created_at) or now
        if (now - created) < timedelta(seconds=_STALE_CLAIM_SECONDS):
            uow.rollback()
            raise business_error(
                "IDEMPOTENCY_IN_PROGRESS",
                "Yêu cầu trùng Idempotency-Key đang được xử lý, vui lòng thử lại",
                409,
                headers={"Retry-After": "2"},
            )
        existing.response_body = ""
        existing.created_at = now
        existing.expires_at = expires
        uow.commit()
        return ClaimResult(claimed=True)

    status_code = existing.response_status
    body = existing.response_body
    uow.rollback()
    return ClaimResult(claimed=False, replay_status=status_code, replay_body=body)


def complete(
    uow: UnitOfWorkProtocol,
    user_id: str,
    key: str,
    response_status: int,
    response_body: str,
) -> None:
    """Persist final response status and body for a claimed idempotency key."""
    existing = uow.idempotency_keys.get_with_lock(user_id, key)
    if existing is None:
        return
    existing.response_status = response_status
    existing.response_body = response_body


def release_claim(uow: UnitOfWorkProtocol, user_id: str, key: str) -> None:
    """Delete a claim row so transient/5xx failures can be retried by the client."""
    uow.idempotency_keys.delete_by_key(user_id, key)


def execute_idempotent(
    uow: UnitOfWorkProtocol,
    *,
    user_id: str,
    key: str,
    payload_dict: dict[str, Any],
    request_id: Optional[str],
    work: Callable[[], tuple[int, str, T]],
) -> Response | T:
    """Run `work()` protected by claim-first idempotency."""
    req_hash = compute_request_hash(payload_dict)
    claim_res = claim(uow, user_id, key, req_hash)
    if not claim_res.claimed:
        return Response(
            content=claim_res.replay_body or "",
            status_code=claim_res.replay_status or 200,
            media_type="application/json",
        )

    try:
        status_code, body_json, result_obj = work()
        complete(uow, user_id, key, status_code, body_json)
        uow.commit()
        return result_obj
    except AppError as exc:
        uow.rollback()
        if exc.status_code >= 500 or exc.code.startswith("IDEMPOTENCY_"):
            release_claim(uow, user_id, key)
            uow.commit()
        else:
            err_body = dict(exc.to_dict())
            if request_id:
                err_body["request_id"] = request_id
            complete(
                uow,
                user_id,
                key,
                exc.status_code,
                json.dumps({"error": err_body}, ensure_ascii=False),
            )
            uow.commit()
        raise
    except Exception:
        uow.rollback()
        release_claim(uow, user_id, key)
        uow.commit()
        raise
