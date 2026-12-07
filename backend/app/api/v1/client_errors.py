"""Unauthenticated rate-limited client error reporting endpoint (FE6)."""
from __future__ import annotations

import json
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from app.core.errors import business_error
from app.core.logging_config import (
    extract_user_id_from_request,
    get_request_id,
    sanitize_data,
)
from app.core.rate_limit import rate_limit_client_error
from app.models import ErrorLog
from app.repositories.uow import UoW
from app.schemas import MessageOut

router = APIRouter()

MAX_CLIENT_ERROR_PAYLOAD_BYTES = 16 * 1024


class ClientErrorReport(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    url: Optional[str] = Field(default=None, max_length=500)
    error_code: Optional[str] = Field(default="CLIENT_ERROR", max_length=64)
    level: str = Field(default="ERROR", pattern="^(WARNING|ERROR|CRITICAL)$")
    stack: Optional[str] = Field(default=None, max_length=4000)
    component_stack: Optional[str] = Field(default=None, max_length=2000)
    release: Optional[str] = Field(default=None, max_length=64)


async def _enforce_client_error_size(request: Request) -> None:
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_CLIENT_ERROR_PAYLOAD_BYTES:
                raise business_error(
                    "PAYLOAD_TOO_LARGE",
                    "Kích thước báo cáo lỗi vượt quá giới hạn 16 KB",
                    413,
                )
        except ValueError:
            pass
    raw_body = await request.body()
    if len(raw_body) > MAX_CLIENT_ERROR_PAYLOAD_BYTES:
        raise business_error(
            "PAYLOAD_TOO_LARGE",
            "Kích thước báo cáo lỗi vượt quá giới hạn 16 KB",
            413,
        )


def _sanitize_client_url(raw_url: Optional[str]) -> Optional[str]:
    """Keep only path (no query string/credentials/PII) truncated to 500 chars."""
    if not raw_url:
        return None
    text = raw_url.strip()
    if not text:
        return None
    parts = urlsplit(text)
    path = parts.path or "/"
    return path[:500]


@router.post(
    "/client-errors",
    response_model=MessageOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_client_error), Depends(_enforce_client_error_size)],
)
def report_client_error(payload: ClientErrorReport, request: Request, uow: UoW):
    details: dict[str, object] = {"source": "CLIENT"}
    if payload.component_stack:
        details["component_stack"] = payload.component_stack[:2000]
    if payload.release:
        details["release"] = payload.release[:64]

    entry = ErrorLog(
        level=payload.level[:16],
        logger_name="client",
        error_code=(payload.error_code or "CLIENT_ERROR")[:64],
        message=payload.message[:2000],
        http_method="CLIENT",
        request_path=_sanitize_client_url(payload.url),
        status_code=None,
        user_id=extract_user_id_from_request(request),
        request_id=get_request_id(request),
        traceback=payload.stack[:4000] if payload.stack else None,
        details_json=json.dumps(sanitize_data(details), ensure_ascii=False),
    )
    uow.error_logs.add(entry)
    uow.commit()
    return MessageOut(message="Đã ghi nhận lỗi client")
