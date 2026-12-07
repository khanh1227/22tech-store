"""Centralized error logging to rotating log file and database (error_logs table)."""
from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import threading
import traceback as tb
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode

from fastapi import Request

from app.core.config import get_settings
from app.core.db import create_session
from app.core.security import decode_access_token
from app.models import ErrorLog

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_MANAGED_HANDLER_ATTR = "_httt01_managed"
request_id_var: ContextVar[Optional[str]] = ContextVar("httt01_request_id", default=None)
client_ip_var: ContextVar[Optional[str]] = ContextVar("httt01_client_ip", default=None)


def get_request_id(request: Optional[Request] = None) -> Optional[str]:
    """Return the active request ID from request.state or contextvar."""
    if request is not None:
        state_req_id = getattr(request.state, "request_id", None)
        if state_req_id:
            return str(state_req_id)
    return request_id_var.get()

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "vnp_securehash",
        "hash_secret",
        "secret",
        "jwt_secret_key",
        "card_number",
        "cvv",
    }
)


def sanitize_data(value: Any) -> Any:
    """Recursively mask sensitive fields before writing details to logs or database."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).strip().lower()
            if key_lower in SENSITIVE_KEYS or any(s in key_lower for s in ("password", "secret", "token", "securehash")):
                sanitized[str(k)] = "***"
            else:
                sanitized[str(k)] = sanitize_data(v)
        return sanitized
    if isinstance(value, (list, tuple)):
        return [sanitize_data(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def sanitize_request_path(request: Request) -> str:
    """Format request path + query string while masking sensitive query parameters."""
    path = request.url.path
    raw_query = request.url.query
    if not raw_query:
        return path[:500]
    pairs = parse_qsl(raw_query, keep_blank_values=True)
    safe_pairs = []
    for k, v in pairs:
        if k.lower() in SENSITIVE_KEYS or "hash" in k.lower() or "token" in k.lower() or "secret" in k.lower():
            safe_pairs.append((k, "***"))
        else:
            safe_pairs.append((k, v))
    full = f"{path}?{urlencode(safe_pairs)}"
    return full[:500]


def extract_user_id_from_request(request: Request) -> Optional[str]:
    """Best-effort extraction of user UUID from Bearer JWT without failing or hitting DB."""
    auth_header = request.headers.get("authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    claims = decode_access_token(token)
    if not claims:
        return None
    sub = claims.get("sub")
    return str(sub)[:36] if sub else None


def resolve_log_file_path(log_dir: str, log_file_name: str) -> Path:
    base = Path(log_dir)
    if not base.is_absolute():
        base = _BACKEND_ROOT / base
    return base / log_file_name


class DatabaseErrorLogHandler(logging.Handler):
    """Logging handler persisting WARNING/ERROR/CRITICAL records into the `error_logs` table."""

    def __init__(self, level: int = logging.WARNING) -> None:
        super().__init__(level=level)
        self._guard = threading.local()

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(self._guard, "in_emit", False):
            return
        self._guard.in_emit = True
        session = None
        try:
            trace_text: Optional[str] = None
            if record.exc_info and any(record.exc_info):
                trace_text = "".join(tb.format_exception(*record.exc_info))
            elif record.stack_info:
                trace_text = str(record.stack_info)

            raw_details = getattr(record, "details", None)
            details_json: Optional[str] = None
            if raw_details is not None:
                details_json = json.dumps(sanitize_data(raw_details), ensure_ascii=False, default=str)

            session = create_session()
            entry = ErrorLog(
                level=record.levelname[:16],
                logger_name=record.name[:100],
                error_code=getattr(record, "error_code", None),
                message=record.getMessage(),
                http_method=getattr(record, "http_method", None),
                request_path=getattr(record, "request_path", None),
                status_code=getattr(record, "status_code", None),
                user_id=getattr(record, "user_id", None),
                request_id=getattr(record, "request_id", None) or request_id_var.get(),
                traceback=trace_text,
                details_json=details_json,
            )
            session.add(entry)
            session.commit()
        except Exception as exc:  # pragma: no cover - defensive fallback
            if session is not None:
                try:
                    session.rollback()
                except Exception:
                    pass
            print(f"[httt01-logging] Failed to write error log to DB: {exc}", file=sys.stderr)
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception:
                    pass
            self._guard.in_emit = False


class _RequestIdFilter(logging.Filter):
    """Attach the active request_id to every log record when missing."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "request_id", None):
            record.request_id = request_id_var.get()
        return True


class _StructuredLogFormatter(logging.Formatter):
    """Human-readable formatter including HTTP/error metadata when present."""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        extras: list[str] = []
        for field in ("request_id", "error_code", "status_code", "http_method", "request_path", "user_id"):
            val = getattr(record, field, None)
            if val is not None:
                extras.append(f"{field}={val}")
        if extras:
            return f"{base} | {' '.join(extras)}"
        return base


class _JsonLogFormatter(logging.Formatter):
    """Single-line JSON formatter for structured stdout log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("request_id", "error_code", "status_code", "http_method", "request_path", "user_id"):
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = val
        raw_details = getattr(record, "details", None)
        if raw_details is not None:
            payload["details"] = sanitize_data(raw_details)
        if record.exc_info and any(record.exc_info):
            payload["traceback"] = "".join(tb.format_exception(*record.exc_info))
        elif record.stack_info:
            payload["traceback"] = str(record.stack_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def _parse_level(name: str, default: int = logging.INFO) -> int:
    return getattr(logging, name.strip().upper(), default)


def shutdown_logging(logger_name: str = "httt01") -> None:
    """Flush and close all managed handlers attached to the application logger."""
    app_logger = logging.getLogger(logger_name)
    for handler in list(app_logger.handlers):
        if getattr(handler, _MANAGED_HANDLER_ATTR, False):
            try:
                handler.flush()
            except Exception:
                pass
            try:
                handler.close()
            except Exception:
                pass
            app_logger.removeHandler(handler)


def configure_logging(logger_name: str = "httt01") -> logging.Logger:
    """Configure console, rotating file, and database error logging idempotently."""
    settings = get_settings()
    app_logger = logging.getLogger(logger_name)
    app_logger.setLevel(_parse_level(settings.LOG_LEVEL, logging.INFO))
    app_logger.propagate = False

    shutdown_logging(logger_name)

    text_formatter = _StructuredLogFormatter(
        fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    use_json = settings.LOG_FORMAT.strip().lower() == "json"
    console_formatter: logging.Formatter = _JsonLogFormatter() if use_json else text_formatter
    req_filter = _RequestIdFilter()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(_parse_level(settings.LOG_LEVEL, logging.INFO))
    console_handler.setFormatter(console_formatter)
    console_handler.addFilter(req_filter)
    setattr(console_handler, _MANAGED_HANDLER_ATTR, True)
    app_logger.addHandler(console_handler)

    if settings.LOG_TO_FILE:
        log_path = resolve_log_file_path(settings.LOG_DIR, settings.LOG_FILE_NAME)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=str(log_path),
            maxBytes=settings.LOG_FILE_MAX_BYTES,
            backupCount=settings.LOG_FILE_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.WARNING)
        file_handler.setFormatter(console_formatter)
        file_handler.addFilter(req_filter)
        setattr(file_handler, _MANAGED_HANDLER_ATTR, True)
        app_logger.addHandler(file_handler)

    if settings.LOG_TO_DB:
        db_min = _parse_level(settings.LOG_DB_MIN_LEVEL, logging.WARNING)
        db_handler = DatabaseErrorLogHandler(level=db_min)
        db_handler.addFilter(req_filter)
        setattr(db_handler, _MANAGED_HANDLER_ATTR, True)
        app_logger.addHandler(db_handler)

    return app_logger


def log_request_error(
    logger: logging.Logger,
    *,
    level: int,
    error_code: str,
    message: str,
    request: Request,
    status_code: int,
    exc: Optional[BaseException] = None,
    details: Any = None,
) -> None:
    """Emit a structured error log record captured by both file and DB handlers."""
    extra = {
        "error_code": error_code,
        "http_method": request.method,
        "request_path": sanitize_request_path(request),
        "status_code": status_code,
        "user_id": extract_user_id_from_request(request),
        "request_id": get_request_id(request),
        "details": details,
    }
    exc_info = (type(exc), exc, exc.__traceback__) if exc is not None else None
    logger.log(level, message, exc_info=exc_info, extra=extra)
