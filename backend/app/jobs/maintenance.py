"""Periodic P2 maintenance jobs: inventory reconcile, sales summary, and retention cleanup."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Optional

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.time import ensure_utc, utcnow
from app.models import ErrorLog, IdempotencyKey, RefreshToken, UserToken
from app.repositories.uow import SqlAlchemyUnitOfWork
from app.services import inventory_service

logger = logging.getLogger("httt01.jobs")


def run_inventory_reconcile_job() -> int:
    with SqlAlchemyUnitOfWork() as uow:
        drifts = inventory_service.reconcile_inventory(uow)
    logger.info("[inventory-reconcile] fixed %s drift(s)", len(drifts))
    return len(drifts)


def run_sales_summary_job() -> int:
    with SqlAlchemyUnitOfWork() as uow:
        updated = inventory_service.rebuild_sales_summary(uow)
    logger.info("[sales-summary] rebuilt %s daily summary row(s)", updated)
    return updated


def run_retention_job(now: Optional[datetime] = None) -> dict[str, int]:
    """Delete aged error_logs and expired/used/revoked ephemeral records.

    NEVER deletes payment_events or audit_events.
    """
    settings = get_settings()
    current_time = ensure_utc(now) or utcnow()
    err_cutoff = current_time - timedelta(days=settings.ERROR_LOG_RETENTION_DAYS)
    tok_cutoff = current_time - timedelta(days=settings.TOKEN_RETENTION_DAYS)

    deleted = {"error_logs": 0, "idempotency_keys": 0, "user_tokens": 0, "refresh_tokens": 0}
    with session_scope() as session:
        res_err = session.execute(delete(ErrorLog).where(ErrorLog.created_at < err_cutoff))
        deleted["error_logs"] = int(getattr(res_err, "rowcount", 0) or 0)

        res_idem = session.execute(
            delete(IdempotencyKey).where(IdempotencyKey.expires_at < current_time)
        )
        deleted["idempotency_keys"] = int(getattr(res_idem, "rowcount", 0) or 0)

        res_ut = session.execute(
            delete(UserToken).where(
                ((UserToken.used_at.isnot(None)) & (UserToken.used_at < tok_cutoff))
                | (UserToken.expires_at < tok_cutoff)
            )
        )
        deleted["user_tokens"] = int(getattr(res_ut, "rowcount", 0) or 0)

        res_rt = session.execute(
            delete(RefreshToken).where(
                ((RefreshToken.revoked_at.isnot(None)) & (RefreshToken.revoked_at < tok_cutoff))
                | (RefreshToken.expires_at < tok_cutoff)
            )
        )
        deleted["refresh_tokens"] = int(getattr(res_rt, "rowcount", 0) or 0)

    logger.info("[retention] cleaned rows=%s", deleted)
    return deleted
