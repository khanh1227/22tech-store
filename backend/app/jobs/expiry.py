"""Sandbox payment expiry job (docs/07 §6): run periodically via cron/worker or CLI."""
from __future__ import annotations

import logging

from app.core.logging_config import configure_logging
from app.repositories.uow import SqlAlchemyUnitOfWork
from app.services.payment_service import cancel_overdue_sandbox_orders

logger = logging.getLogger("httt01.jobs")


def run_expiry_job() -> int:
    configure_logging()
    try:
        with SqlAlchemyUnitOfWork() as uow:
            cancelled = cancel_overdue_sandbox_orders(uow)
        logger.info("[expiry-job] cancelled %s overdue sandbox order(s)", cancelled)
        return cancelled
    except Exception as exc:
        logger.exception(
            "Expiry job failed: %s",
            exc,
            extra={"error_code": "EXPIRY_JOB_FAILED"},
        )
        raise


if __name__ == "__main__":
    run_expiry_job()
