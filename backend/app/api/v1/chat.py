"""Customer chatbot endpoint (Server-Sent Events)."""
from __future__ import annotations

import json
from typing import Iterator, Literal, Optional

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from fastapi.security.utils import get_authorization_scheme_param
from pydantic import BaseModel, Field

from app.core.auth import get_current_user
from app.core.config import get_settings
from app.core.errors import AppError, business_error
from app.core.logging_config import get_request_id
from app.core.network import get_client_ip
from app.core.rate_limit import SlidingWindowRateLimiter
from app.integrations.llm import chatbot_configured, get_llm_provider
from app.repositories.uow import UoW, SqlAlchemyUnitOfWork
from app.services import chatbot_service

router = APIRouter()

chat_limiter = SlidingWindowRateLimiter(
    max_requests=get_settings().CHATBOT_RATE_LIMIT_PER_MINUTE, window_seconds=60, scope="chat"
)


class ChatMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    messages: list[ChatMessageIn] = Field(min_length=1, max_length=60)


def _optional_user_id(request: Request, uow: UoW) -> Optional[str]:
    """Resolve the logged-in user if a valid bearer token is sent; anonymous otherwise."""
    scheme, token = get_authorization_scheme_param(request.headers.get("authorization"))
    if scheme.lower() != "bearer" or not token:
        return None
    from fastapi.security import HTTPAuthorizationCredentials

    try:
        user = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), uow)
    except AppError:
        return None
    return user.id


def _sse(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post(
    "/chat",
    responses={200: {"content": {"text/event-stream": {}}, "description": "SSE stream of chat events"}},
)
def chat(payload: ChatRequest, request: Request, uow: UoW) -> StreamingResponse:
    if not chatbot_configured():
        raise business_error("FEATURE_DISABLED", "Trợ lý ảo chưa được cấu hình", 503)
    user_id = _optional_user_id(request, uow)
    chat_limiter.check(f"chat:{user_id or get_client_ip(request, fallback='unknown')}")
    history = chatbot_service.sanitize_history([m.model_dump() for m in payload.messages])
    if not history or history[-1]["role"] != "user":
        raise business_error("VALIDATION_ERROR", "Tin nhắn cuối phải là câu hỏi của khách", 422)
    provider = get_llm_provider()
    request_id = get_request_id(request)

    def stream() -> Iterator[str]:
        # Own Unit of Work: the request-scoped session may be closed before streaming finishes.
        with SqlAlchemyUnitOfWork() as stream_uow:
            for event in chatbot_service.run_chat(
                provider=provider,
                uow=stream_uow,
                user_id=user_id,
                history=history,
                request_id=request_id,
            ):
                yield _sse(event)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
