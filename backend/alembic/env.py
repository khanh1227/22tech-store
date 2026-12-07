"""Alembic environment for MySQL and SQLite."""
import os

from sqlalchemy import create_engine, inspect
from alembic import context
from app.core.config import get_settings
from app.models import Base

config = context.config
# Skip fileConfig entirely — the alembic logging config in this project is
# intentionally minimal and can conflict with the host process's logger setup.
# Migration output still goes to stdout/stderr via the default logger.

target_metadata = Base.metadata


def _db_url() -> str:
    # Environment variable wins; fall back to alembic.ini.
    env = os.environ.get("DATABASE_URL")
    if env:
        return env
    return get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    url = _db_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _db_url()
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    with engine.connect() as connection:
        if connection.dialect.name == "mysql":
            # The P2 revision identifier exceeds Alembic's default VARCHAR(32).
            # Prepare the bookkeeping table before applying any revisions.
            inspector = inspect(connection)
            if not inspector.has_table("alembic_version"):
                connection.exec_driver_sql(
                    "CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL PRIMARY KEY)"
                )
            elif inspector.get_columns("alembic_version")[0]["type"].length < 64:
                connection.exec_driver_sql(
                    "ALTER TABLE alembic_version MODIFY version_num VARCHAR(64) NOT NULL"
                )
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
