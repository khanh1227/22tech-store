"""FastAPI application factory (docs/03 §1: /docs OpenAPI, CORS, error envelope)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from pathlib import Path
import re
import secrets
from typing import Any
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.db import check_db_health, dispose_engine
from app.core.errors import AppError
from app.core.logging_config import (
    client_ip_var,
    configure_logging,
    get_request_id,
    log_request_error,
    request_id_var,
    shutdown_logging,
)
from app.core.metrics import PrometheusMetricsMiddleware, render_prometheus_metrics
from app.core.network import _is_trusted, _parse_trusted_proxies

logger = logging.getLogger("httt01")
_VALID_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


class RequestIDMiddleware:
    """ASGI middleware reading or generating X-Request-ID and binding it to request/log context."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = ""
        for name, value in scope.get("headers", ()):
            if name.lower() == b"x-request-id":
                incoming = value.decode("latin-1", errors="ignore").strip()
                break

        req_id = incoming if _VALID_REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = req_id
        token = request_id_var.set(req_id)

        client_tuple = scope.get("client")
        peer_ip = client_tuple[0] if client_tuple else "127.0.0.1"
        trusted_nets = _parse_trusted_proxies(get_settings().TRUSTED_PROXIES)
        resolved_ip = peer_ip
        if _is_trusted(peer_ip, trusted_nets):
            for name, value in scope.get("headers", ()):
                if name.lower() == b"x-forwarded-for":
                    xff = value.decode("latin-1", errors="ignore")
                    parts = [p.strip() for p in xff.split(",") if p.strip()]
                    for cand in reversed(parts):
                        if not _is_trusted(cand, trusted_nets):
                            resolved_ip = cand
                            break
                    else:
                        if parts:
                            resolved_ip = parts[0]
                    break
        ip_token = client_ip_var.set(resolved_ip)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in message.get("headers", ())
                    if k.lower() != b"x-request-id"
                ]
                headers.append((b"x-request-id", req_id.encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            client_ip_var.reset(ip_token)
            request_id_var.reset(token)


class SecurityHeadersMiddleware:
    """Attach baseline HTTP security headers and Cache-Control: no-store on /auth/*."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_auth_route = path.startswith("/api/v1/auth") or path.startswith("/auth")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", ()))
                existing = {k.lower() for k, _ in headers}
                if b"x-content-type-options" not in existing:
                    headers.append((b"x-content-type-options", b"nosniff"))
                if b"x-frame-options" not in existing:
                    headers.append((b"x-frame-options", b"DENY"))
                if b"referrer-policy" not in existing:
                    headers.append((b"referrer-policy", b"strict-origin-when-cross-origin"))
                if b"x-app-version" not in existing:
                    app_ver = (get_settings().APP_VERSION or "dev").encode("ascii", errors="ignore")
                    headers.append((b"x-app-version", app_ver))
                if is_auth_route:
                    headers = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _error_response(
    request: Request,
    status_code: int,
    error_body: dict[str, Any],
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    req_id = get_request_id(request)
    payload = dict(error_body)
    headers: dict[str, str] = dict(extra_headers or {})
    headers["X-App-Version"] = get_settings().APP_VERSION
    if req_id:
        payload["request_id"] = req_id
        headers["X-Request-ID"] = req_id
    return JSONResponse(status_code=status_code, content={"error": payload}, headers=headers)


async def _expiry_worker(interval_seconds: int) -> None:
    from app.jobs.expiry import run_expiry_job

    while True:
        try:
            await asyncio.to_thread(run_expiry_job)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Background expiry worker iteration failed: %s", exc)
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    settings = get_settings()
    worker_task: asyncio.Task | None = None
    if settings.RUN_BACKGROUND_JOBS and settings.APP_ENV.strip().lower() != "test":
        worker_task = asyncio.create_task(_expiry_worker(60))
    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
        shutdown_logging()
        dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    is_prod = settings.APP_ENV.strip().lower() == "production"
    show_docs = (not is_prod) or settings.ENABLE_API_DOCS
    app = FastAPI(
        title="HTTT01 REST API",
        version="1.0.0",
        description="Cửa hàng thiết bị công nghệ — online + counter + sandbox payment.",
        lifespan=lifespan,
        docs_url="/docs" if show_docs else None,
        redoc_url="/redoc" if show_docs else None,
        openapi_url="/openapi.json" if show_docs else None,
    )

    origins = [o.strip() for o in settings.FRONTEND_ORIGIN.split(",") if o.strip()]
    if not origins:
        origins = [settings.FRONTEND_BASE_URL]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(PrometheusMetricsMiddleware)
    app.add_middleware(RequestIDMiddleware)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        log_level = logging.ERROR if exc.status_code >= 500 else logging.WARNING
        log_request_error(
            logger,
            level=log_level,
            error_code=exc.code,
            message=exc.message,
            request=request,
            status_code=exc.status_code,
            exc=exc if exc.status_code >= 500 else None,
            details=exc.details,
        )
        return _error_response(
            request,
            exc.status_code,
            exc.to_dict(),
            extra_headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        log_request_error(
            logger,
            level=logging.WARNING,
            error_code="VALIDATION_ERROR",
            message="Dữ liệu không hợp lệ",
            request=request,
            status_code=422,
            details=exc.errors(),
        )
        return _error_response(
            request,
            422,
            {
                "code": "VALIDATION_ERROR",
                "message": "Dữ liệu không hợp lệ",
                "details": exc.errors(),
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        detail = exc.detail
        code = detail.get("code", "BAD_REQUEST") if isinstance(detail, dict) else "BAD_REQUEST"
        message = detail.get("message", str(detail)) if isinstance(detail, dict) else str(detail)
        log_request_error(
            logger,
            level=logging.ERROR if exc.status_code >= 500 else logging.WARNING,
            error_code=str(code),
            message=str(message),
            request=request,
            status_code=exc.status_code,
            details=detail if isinstance(detail, dict) else None,
        )
        if isinstance(detail, dict) and "code" in detail:
            return _error_response(request, exc.status_code, detail)
        return _error_response(
            request,
            exc.status_code,
            {"code": "BAD_REQUEST", "message": str(detail)},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        log_request_error(
            logger,
            level=logging.ERROR,
            error_code="CONFLICT",
            message="Database integrity error",
            request=request,
            status_code=409,
            exc=exc,
        )
        return _error_response(
            request,
            409,
            {"code": "CONFLICT", "message": "Dữ liệu xung đột với bản ghi hiện có"},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        log_request_error(
            logger,
            level=logging.ERROR,
            error_code="INTERNAL_ERROR",
            message=f"Unhandled server exception: {exc}",
            request=request,
            status_code=500,
            exc=exc,
        )
        return _error_response(
            request,
            500,
            {"code": "INTERNAL_ERROR", "message": "Lỗi hệ thống nội bộ"},
        )

    @app.get("/health/live", tags=["meta"])
    def health_live():
        return {"status": "ok", "version": get_settings().APP_VERSION}

    @app.get("/sitemap.xml", tags=["meta"], include_in_schema=False)
    def sitemap_xml():
        from xml.sax.saxutils import escape as xml_escape
        from app.repositories.uow import SqlAlchemyUnitOfWork
        from app.services import catalog_service

        base_url = get_settings().FRONTEND_BASE_URL.rstrip("/")
        urls: list[tuple[str, str | None]] = [(f"{base_url}/", None)]
        with SqlAlchemyUnitOfWork() as uow:
            categories, products = catalog_service.list_sitemap_data(uow)
            for cat in categories:
                urls.append((f"{base_url}/?category={cat.id}", None))
            for prod in products:
                slug_or_id = prod.slug or prod.id
                lastmod_dt = prod.updated_at or prod.created_at
                lastmod = lastmod_dt.date().isoformat() if lastmod_dt else None
                urls.append((f"{base_url}/products/{slug_or_id}", lastmod))

        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        ]
        for loc, lastmod in urls:
            lines.append("  <url>")
            lines.append(f"    <loc>{xml_escape(loc)}</loc>")
            if lastmod:
                lines.append(f"    <lastmod>{lastmod}</lastmod>")
            lines.append("  </url>")
        lines.append("</urlset>")
        return Response(content="\n".join(lines) + "\n", media_type="application/xml; charset=utf-8")

    @app.get("/health/ready", tags=["meta"])
    def health_ready():
        if check_db_health():
            return {"status": "ready", "database": "ok"}
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "error"},
        )

    @app.get("/healthz", tags=["meta"])
    def healthz():
        return {"status": "ok", "env": settings.APP_ENV}

    @app.get("/api/v1/health", tags=["meta"])
    def api_health():
        return {"status": "ok"}

    @app.get("/metrics", tags=["meta"], include_in_schema=False)
    def prometheus_metrics(request: Request):
        cur_settings = get_settings()
        expected_token = (cur_settings.METRICS_TOKEN or "").strip()
        is_prod = cur_settings.APP_ENV.strip().lower() == "production"
        if expected_token:
            auth_header = request.headers.get("authorization", "")
            prefix = "bearer "
            if not auth_header.lower().startswith(prefix):
                return _error_response(
                    request, 401, {"code": "UNAUTHORIZED", "message": "Missing metrics bearer token"}
                )
            provided = auth_header[len(prefix) :].strip()
            if not secrets.compare_digest(provided, expected_token):
                return _error_response(
                    request, 403, {"code": "FORBIDDEN", "message": "Invalid metrics bearer token"}
                )
        elif is_prod:
            return _error_response(
                request,
                403,
                {"code": "FORBIDDEN", "message": "METRICS_TOKEN is required in production"},
            )

        payload, media_type = render_prometheus_metrics()
        return Response(content=payload, media_type=media_type)

    @app.get("/media/{file_path:path}", tags=["meta"], include_in_schema=False)
    def serve_local_media(file_path: str):
        cur_settings = get_settings()
        if (cur_settings.STORAGE_BACKEND or "local").strip().lower() != "local":
            raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Not found"})
        root = Path(cur_settings.MEDIA_ROOT).resolve()
        candidate = (root / file_path).resolve()
        if root not in candidate.parents or not candidate.is_file():
            raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Media not found"})
        return FileResponse(candidate)

    from app.api.v1 import (
        admin,
        auth,
        cart,
        chat,
        config,
        catalog,
        client_errors,
        inventory,
        orders,
        payments,
        staff,
    )

    for router_module in (auth, cart, catalog, chat, config, orders, payments, staff, inventory, admin, client_errors):
        app.include_router(router_module.router, prefix="/api/v1")

    return app


app = create_app()
