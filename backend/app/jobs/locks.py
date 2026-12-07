"""Distributed lock for background worker ticks (Redis SET NX EX or DB job_locks)."""
from __future__ import annotations

from datetime import timedelta
import logging
import os
import socket
import uuid

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.time import utcnow
from app.models import JobLock

logger = logging.getLogger("httt01.jobs")

_RELEASE_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


def default_owner_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def acquire_job_lock(name: str, ttl_seconds: int = 55, owner: str | None = None) -> str | None:
    """Attempt to acquire a distributed lock. Returns owner token if acquired, else None."""
    settings = get_settings()
    lock_owner = owner or default_owner_id()
    redis_url = (settings.REDIS_URL or "").strip()
    if redis_url:
        try:
            import redis

            client = redis.Redis.from_url(redis_url, decode_responses=True)
            ok = client.set(f"job_lock:{name}", lock_owner, nx=True, ex=ttl_seconds)
            return lock_owner if ok else None
        except Exception as exc:
            logger.warning("Redis job lock failed (%s); falling back to DB lock", exc)

    now = utcnow()
    until = now + timedelta(seconds=ttl_seconds)
    with session_scope() as session:
        res = session.execute(
            update(JobLock)
            .where(JobLock.name == name, JobLock.locked_until <= now)
            .values(locked_until=until, owner=lock_owner)
        )
        if getattr(res, "rowcount", 0) == 1:
            return lock_owner
        try:
            session.add(JobLock(name=name, locked_until=until, owner=lock_owner))
            session.flush()
            return lock_owner
        except IntegrityError:
            session.rollback()
            return None


def release_job_lock(name: str, owner: str) -> None:
    """Release a previously acquired lock owned by `owner`."""
    settings = get_settings()
    redis_url = (settings.REDIS_URL or "").strip()
    if redis_url:
        try:
            import redis

            client = redis.Redis.from_url(redis_url, decode_responses=True)
            client.eval(_RELEASE_LUA, 1, f"job_lock:{name}", owner)
            return
        except Exception:
            pass

    try:
        with session_scope() as session:
            session.execute(
                delete(JobLock).where(JobLock.name == name, JobLock.owner == owner)
            )
    except Exception:
        pass
