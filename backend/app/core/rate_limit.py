"""Sliding-window rate limiter with Redis backend and in-memory fallback."""
from __future__ import annotations

from collections import defaultdict, deque
import logging
import threading
import time
import uuid

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import business_error
from app.core.network import get_client_ip

logger = logging.getLogger("httt01.rate_limit")


class SlidingWindowRateLimiter:
    """Thread-safe sliding window limiter supporting optional Redis backend."""

    def __init__(self, max_requests: int, window_seconds: int, *, scope: str = "default") -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _check_memory(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise business_error(
                    "RATE_LIMITED",
                    "Quá nhiều yêu cầu, vui lòng thử lại sau ít phút",
                    429,
                )
            q.append(now)

    def _check_redis(self, redis_url: str, key: str) -> bool:
        try:
            import redis

            client = redis.Redis.from_url(redis_url, decode_responses=True)
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - (self.window_seconds * 1000)
            rkey = f"rl:{self.scope}:{key}"
            member = f"{now_ms}:{uuid.uuid4().hex[:8]}"
            pipe = client.pipeline(transaction=True)
            pipe.zremrangebyscore(rkey, 0, cutoff_ms)
            pipe.zcard(rkey)
            pipe.zadd(rkey, {member: now_ms})
            pipe.expire(rkey, self.window_seconds + 1)
            results = pipe.execute()
            prior_count = int(results[1])
            if prior_count >= self.max_requests:
                client.zrem(rkey, member)
                raise business_error(
                    "RATE_LIMITED",
                    "Quá nhiều yêu cầu, vui lòng thử lại sau ít phút",
                    429,
                )
            return True
        except Exception as exc:
            if getattr(exc, "code", None) == "RATE_LIMITED":
                raise
            logger.warning("Redis rate limiter error (%s); falling back to memory", exc)
            return False

    def check(self, key: str) -> None:
        redis_url = (get_settings().REDIS_URL or "").strip()
        if redis_url and self._check_redis(redis_url, key):
            return
        self._check_memory(key)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60, scope="login")
register_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60, scope="register")
forgot_password_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60, scope="forgot_pw")
client_error_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60, scope="client_error")


def _client_key(request: Request, scope: str) -> str:
    ip = get_client_ip(request, fallback="unknown")
    return f"{scope}:{ip}"


def rate_limit_login(request: Request) -> None:
    if get_settings().APP_ENV.strip().lower() == "test":
        return
    login_limiter.check(_client_key(request, "login"))


def rate_limit_register(request: Request) -> None:
    if get_settings().APP_ENV.strip().lower() == "test":
        return
    register_limiter.check(_client_key(request, "register"))


def rate_limit_forgot_password(request: Request) -> None:
    if get_settings().APP_ENV.strip().lower() == "test":
        return
    forgot_password_limiter.check(_client_key(request, "forgot_pw"))


def rate_limit_client_error(request: Request) -> None:
    if get_settings().APP_ENV.strip().lower() == "test":
        return
    client_error_limiter.check(_client_key(request, "client_error"))
