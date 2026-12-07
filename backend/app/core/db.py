"""Database engine and session lifecycle management (SQLAlchemy 2.0 sync)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _resolve_url() -> tuple[str, dict]:
    settings = get_settings()
    url = settings.DATABASE_URL
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        if ":memory:" in url:
            url = "sqlite:///file:httt01mem?mode=memory&cache=shared"
        kwargs["connect_args"] = {"check_same_thread": False}
    elif url.startswith("mysql"):
        kwargs["pool_size"] = settings.DB_POOL_SIZE
        kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
        kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT
        kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE
        read_timeout_sec = max(1, (settings.DB_STATEMENT_TIMEOUT_MS + 999) // 1000)
        kwargs["connect_args"] = {"read_timeout": read_timeout_sec}
    else:
        kwargs["pool_size"] = settings.DB_POOL_SIZE
        kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
        kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT
        kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE
    return url, kwargs


engine: Optional[Engine] = None
SessionFactory: Optional[sessionmaker[Session]] = None
_engine_url: Optional[str] = None


def _attach_mysql_session_timeout(target_engine: Engine, timeout_ms: int) -> None:
    if target_engine.dialect.name != "mysql" or timeout_ms <= 0:
        return

    @event.listens_for(target_engine, "connect")
    def _set_max_execution_time(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f"SET SESSION max_execution_time = {int(timeout_ms)}")
        finally:
            cursor.close()


def _ensure_engine() -> None:
    global engine, SessionFactory, _engine_url
    settings = get_settings()
    url, kwargs = _resolve_url()
    if url != _engine_url or engine is None or SessionFactory is None:
        if engine is not None:
            engine.dispose()
        engine = create_engine(url, echo=settings.DB_ECHO, **kwargs)
        _attach_mysql_session_timeout(engine, settings.DB_STATEMENT_TIMEOUT_MS)
        SessionFactory = sessionmaker(
            bind=engine, autoflush=False, expire_on_commit=False, future=True
        )
        _engine_url = url


# Initial binding at import so `from app.core.db import engine` works immediately.
_ensure_engine()


def dispose_engine() -> None:
    """Dispose active DB connection pool (called on application shutdown)."""
    global engine
    if engine is not None:
        engine.dispose()


def check_db_health() -> bool:
    """Execute a lightweight SELECT 1 readiness check against the configured DB."""
    _ensure_engine()
    if engine is None:
        return False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def create_session() -> Session:
    """Open a fresh SQLAlchemy Session bound to the current engine."""
    _ensure_engine()
    assert SessionFactory is not None
    return SessionFactory()


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a Session closed after request completion."""
    session = create_session()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Context manager for scripts/jobs/tests managing commit/rollback."""
    session = create_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
