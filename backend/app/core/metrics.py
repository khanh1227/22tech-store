"""Prometheus observability metrics, HTTP middleware, and multiprocess scrape helper (O3)."""
from __future__ import annotations

import os
from pathlib import Path
import time

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)
from sqlalchemy import func, select
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

# Ensure PROMETHEUS_MULTIPROC_DIR is exported to os.environ before creating metrics if configured.
_multiproc_dir = (get_settings().PROMETHEUS_MULTIPROC_DIR or "").strip()
if _multiproc_dir:
    os.environ.setdefault("PROMETHEUS_MULTIPROC_DIR", _multiproc_dir)
    Path(_multiproc_dir).mkdir(parents=True, exist_ok=True)

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests processed",
    ["method", "route", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

ORDERS_CREATED_TOTAL = Counter(
    "orders_created_total",
    "Total orders created by source",
    ["source"],
)

IPN_TOTAL = Counter(
    "ipn_total",
    "Total VNPAY IPN callbacks processed by RspCode",
    ["rsp_code"],
)

PAYMENT_REVIEW_QUEUE = Gauge(
    "payment_review_queue",
    "Number of payments currently flagged requires_review",
    multiprocess_mode="max",
)

OUTBOX_PENDING = Gauge(
    "outbox_pending",
    "Number of pending outbox messages",
    multiprocess_mode="max",
)

JOB_LAST_SUCCESS_TIMESTAMP = Gauge(
    "job_last_success_timestamp",
    "Unix timestamp of the last successful execution per background job",
    ["job"],
    multiprocess_mode="max",
)


CHATBOT_REQUESTS_TOTAL = Counter(
    "chatbot_requests_total",
    "Chatbot requests by outcome (ok, error, budget, rounds_exhausted)",
    ["outcome"],
)

CHATBOT_TOKENS_TOTAL = Counter(
    "chatbot_tokens_total",
    "LLM tokens used by the chatbot",
    ["kind"],
)

CHATBOT_TOOL_CALLS_TOTAL = Counter(
    "chatbot_tool_calls_total",
    "Chatbot tool calls by tool name",
    ["tool"],
)

CHATBOT_DURATION_SECONDS = Histogram(
    "chatbot_duration_seconds",
    "End-to-end chatbot request duration in seconds",
    buckets=(0.5, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0, 60.0),
)


def record_job_success(job_name: str, ts: float | None = None) -> None:
    JOB_LAST_SUCCESS_TIMESTAMP.labels(job=job_name).set(ts if ts is not None else time.time())


def refresh_db_gauges() -> None:
    """Update live queue gauges from the database before rendering /metrics."""
    from app.core.db import session_scope
    from app.core.enums import OutboxStatus
    from app.models import OutboxMessage, Payment

    try:
        with session_scope() as session:
            review_cnt = session.scalar(
                select(func.count(Payment.id)).where(Payment.requires_review.is_(True))
            )
            pending_cnt = session.scalar(
                select(func.count(OutboxMessage.id)).where(
                    OutboxMessage.status == OutboxStatus.PENDING.value
                )
            )
            PAYMENT_REVIEW_QUEUE.set(int(review_cnt or 0))
            OUTBOX_PENDING.set(int(pending_cnt or 0))
    except Exception:
        # Never fail /metrics scrape if transient DB issue occurs; other metrics remain available.
        pass


def render_prometheus_metrics() -> tuple[bytes, str]:
    refresh_db_gauges()
    multiproc = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "").strip()
    if multiproc:
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry), CONTENT_TYPE_LATEST
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


class PrometheusMetricsMiddleware:
    """ASGI middleware recording request count and latency by FastAPI route template."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        status_code = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed = max(0.0, time.perf_counter() - start)
            route = scope.get("route")
            route_tmpl = getattr(route, "path", None) or path or "unknown"
            status_str = str(status_code)
            HTTP_REQUESTS_TOTAL.labels(method=method, route=route_tmpl, status=status_str).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=method, route=route_tmpl, status=status_str
            ).observe(elapsed)
