"""Standalone background job worker (`python -m app.jobs.worker`).

Runs periodic maintenance jobs (sandbox payment expiry / QueryDR reconciliation,
outbox dispatch, inventory_reconcile every 10 min, sales_summary every 15 min,
and daily retention cleanup) outside API processes using distributed job locks.
"""
from __future__ import annotations

import logging
import signal
import threading
import time
from typing import Callable, Optional

from app.core.db import dispose_engine
from app.core.logging_config import configure_logging, shutdown_logging
from app.core.metrics import record_job_success
from app.jobs.expiry import run_expiry_job
from app.jobs.locks import acquire_job_lock, release_job_lock
from app.jobs.maintenance import (
    run_inventory_reconcile_job,
    run_retention_job,
    run_sales_summary_job,
)

logger = logging.getLogger("httt01.worker")
_DEFAULT_INTERVAL_SECONDS = 60
_RECONCILE_INTERVAL_SECONDS = 600
_SALES_SUMMARY_INTERVAL_SECONDS = 900
_RETENTION_INTERVAL_SECONDS = 86400


def run_outbox_job() -> int:
    """Dispatch pending outbox email messages."""
    try:
        from app.services.outbox_service import dispatch_pending_outbox
    except ImportError:
        return 0
    return dispatch_pending_outbox()


def _run_locked_job(job_name: str, lock_ttl: int, fn: Callable[[], object]) -> None:
    lock_owner = None
    try:
        lock_owner = acquire_job_lock(job_name, ttl_seconds=lock_ttl)
        if lock_owner is None:
            logger.debug("Skipping %s; lock held by another instance", job_name)
            return
        fn()
        record_job_success(job_name)
    except Exception as exc:
        logger.warning("Worker job %s failed: %s", job_name, exc)
    finally:
        if lock_owner is not None:
            release_job_lock(job_name, lock_owner)


def run_worker(
    interval_seconds: int = _DEFAULT_INTERVAL_SECONDS,
    *,
    stop_event: Optional[threading.Event] = None,
    max_iterations: Optional[int] = None,
) -> None:
    """Loop executing scheduled jobs with distributed locks."""
    configure_logging()
    stopper = stop_event or threading.Event()
    iterations = 0
    last_reconcile = 0.0
    last_summary = 0.0
    last_retention = 0.0

    logger.info("Background worker started (interval=%ss)", interval_seconds)
    try:
        while not stopper.is_set():
            lock_owner = None
            try:
                lock_owner = acquire_job_lock("worker_tick", ttl_seconds=max(30, interval_seconds - 5))
                if lock_owner is not None:
                    run_expiry_job()
                    record_job_success("expiry")
                    run_outbox_job()
                    record_job_success("outbox")
                else:
                    logger.debug("Skipping worker tick; lock held by another instance")
            except Exception as exc:
                logger.warning("Worker iteration failed: %s", exc)
            finally:
                if lock_owner is not None:
                    release_job_lock("worker_tick", lock_owner)

            now_mono = time.monotonic()
            if last_reconcile == 0.0 or (now_mono - last_reconcile) >= _RECONCILE_INTERVAL_SECONDS:
                _run_locked_job("inventory_reconcile", 120, run_inventory_reconcile_job)
                last_reconcile = now_mono

            if last_summary == 0.0 or (now_mono - last_summary) >= _SALES_SUMMARY_INTERVAL_SECONDS:
                _run_locked_job("sales_summary", 120, run_sales_summary_job)
                last_summary = now_mono

            if last_retention == 0.0 or (now_mono - last_retention) >= _RETENTION_INTERVAL_SECONDS:
                _run_locked_job("retention", 300, run_retention_job)
                last_retention = now_mono

            iterations += 1
            if max_iterations is not None and iterations >= max_iterations:
                break
            if stopper.wait(timeout=interval_seconds):
                break
    finally:
        logger.info("Background worker stopping")
        shutdown_logging()
        dispose_engine()


def main() -> int:
    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; shutting down worker gracefully", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    run_worker(stop_event=stop_event)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
