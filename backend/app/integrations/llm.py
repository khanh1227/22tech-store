"""LLM provider abstraction for the customer chatbot.

The chat service only depends on `LLMProvider`; the concrete vendor is chosen by the
`LLM_PROVIDER` setting so another vendor can be added without touching the service.
`DeepSeekProvider` talks to DeepSeek's OpenAI-compatible Chat Completions API with httpx.
`FakeLLMProvider` returns scripted turns for tests (no network).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from typing import Any, Iterator, Optional, Protocol, Union

import httpx

from app.core.config import get_settings

logger = logging.getLogger("httt01.chatbot")


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string as produced by the model (may be invalid)


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class TextDelta:
    text: str


@dataclass
class Completion:
    """Last event of one model turn."""

    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: Optional[str] = None
    usage: Usage = field(default_factory=Usage)


StreamEvent = Union[TextDelta, Completion]


class LLMError(Exception):
    """Provider failure. `kind` is one of: config, auth, balance, rate_limit, timeout, upstream, bad_response."""

    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


class LLMProvider(Protocol):
    name: str

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        max_tokens: int,
    ) -> Iterator[StreamEvent]: ...


_STATUS_KIND = {401: "auth", 402: "balance", 429: "rate_limit", 408: "timeout", 504: "timeout"}


class DeepSeekProvider:
    """DeepSeek Chat Completions (OpenAI-compatible), streaming, thinking disabled for chat latency."""

    name = "deepseek"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._api_key = api_key
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._timeout = httpx.Timeout(timeout_seconds, connect=10.0)
        self._transport = transport

    def _payload(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_tokens: int) -> dict:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": max_tokens,
            # Non-thinking mode: faster replies, and reasoning_content never has to be passed back.
            "thinking": {"type": "disabled"},
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return payload

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        max_tokens: int,
    ) -> Iterator[StreamEvent]:
        headers = {"Authorization": f"Bearer {self._api_key}", "Accept": "text/event-stream"}
        calls: dict[int, dict[str, str]] = {}
        finish_reason: Optional[str] = None
        usage = Usage()
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                with client.stream(
                    "POST", self._url, json=self._payload(messages, tools, max_tokens), headers=headers
                ) as resp:
                    if resp.status_code != 200:
                        resp.read()
                        kind = _STATUS_KIND.get(resp.status_code, "upstream")
                        raise LLMError(kind, f"HTTP {resp.status_code}")
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError as exc:
                            raise LLMError("bad_response", "invalid stream chunk") from exc
                        if chunk.get("usage"):
                            u = chunk["usage"]
                            usage = Usage(
                                prompt_tokens=int(u.get("prompt_tokens") or 0),
                                completion_tokens=int(u.get("completion_tokens") or 0),
                                cache_hit_tokens=int(u.get("prompt_cache_hit_tokens") or 0),
                            )
                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}
                            text = delta.get("content")
                            if text:
                                yield TextDelta(text)
                            for tc in delta.get("tool_calls") or []:
                                slot = calls.setdefault(int(tc.get("index", 0)), {"id": "", "name": "", "arguments": ""})
                                if tc.get("id"):
                                    slot["id"] = tc["id"]
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    slot["name"] = fn["name"]
                                if fn.get("arguments"):
                                    slot["arguments"] += fn["arguments"]
                            if choice.get("finish_reason"):
                                finish_reason = choice["finish_reason"]
        except httpx.TimeoutException as exc:
            raise LLMError("timeout", type(exc).__name__) from exc
        except httpx.HTTPError as exc:
            raise LLMError("upstream", type(exc).__name__) from exc
        tool_calls = [
            ToolCall(id=c["id"] or f"call_{i}", name=c["name"], arguments=c["arguments"] or "{}")
            for i, c in sorted(calls.items())
            if c["name"]
        ]
        yield Completion(tool_calls=tool_calls, finish_reason=finish_reason, usage=usage)


@dataclass
class FakeTurn:
    text: str = ""
    tool_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    error: Optional[str] = None  # LLMError kind to raise instead
    usage: Usage = field(default_factory=lambda: Usage(prompt_tokens=100, completion_tokens=20))


class FakeLLMProvider:
    """Scripted provider for tests. Records every request it receives."""

    name = "fake"

    def __init__(self, turns: list[FakeTurn]) -> None:
        self._turns = list(turns)
        self.requests: list[dict[str, Any]] = []

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        max_tokens: int,
    ) -> Iterator[StreamEvent]:
        self.requests.append({"messages": json.loads(json.dumps(messages)), "tools": tools, "max_tokens": max_tokens})
        turn = self._turns.pop(0) if self._turns else FakeTurn(text="(hết kịch bản)")
        if turn.error:
            raise LLMError(turn.error, "fake")
        if turn.text:
            for i in range(0, len(turn.text), 8):
                yield TextDelta(turn.text[i : i + 8])
        calls = [
            ToolCall(id=f"call_{len(self.requests)}_{i}", name=name, arguments=json.dumps(args, ensure_ascii=False))
            for i, (name, args) in enumerate(turn.tool_calls)
        ]
        yield Completion(tool_calls=calls, finish_reason="tool_calls" if calls else "stop", usage=turn.usage)


_provider_override: Optional[LLMProvider] = None


def set_llm_provider_override(provider: Optional[LLMProvider]) -> None:
    """Test hook: force a provider (None restores settings-based selection)."""
    global _provider_override
    _provider_override = provider


def chatbot_configured() -> bool:
    if _provider_override is not None:
        return True
    s = get_settings()
    if not s.CHATBOT_ENABLED:
        return False
    if (s.LLM_PROVIDER or "").strip().lower() == "deepseek":
        return bool((s.DEEPSEEK_API_KEY or "").strip())
    return False


def get_llm_provider() -> LLMProvider:
    if _provider_override is not None:
        return _provider_override
    s = get_settings()
    vendor = (s.LLM_PROVIDER or "").strip().lower()
    if vendor == "deepseek":
        key = (s.DEEPSEEK_API_KEY or "").strip()
        if not key:
            raise LLMError("config", "DEEPSEEK_API_KEY is not set")
        return DeepSeekProvider(
            api_key=key,
            base_url=s.DEEPSEEK_BASE_URL,
            model=s.DEEPSEEK_MODEL,
            timeout_seconds=float(s.CHATBOT_TIMEOUT_SECONDS),
        )
    raise LLMError("config", f"unknown LLM_PROVIDER {vendor!r}")
