"""Create the initial ADMIN account from environment variables only (no demo data).

Usage:
    BOOTSTRAP_ADMIN_EMAIL=admin@example.com \
    BOOTSTRAP_ADMIN_PASSWORD='...' \
    BOOTSTRAP_ADMIN_NAME='System Admin' \
    python -m scripts.bootstrap_admin
"""
from __future__ import annotations

import os
import sys

from sqlalchemy import select

from app.core.db import session_scope
from app.core.enums import Role, UserStatus
from app.core.security import hash_password
from app.models import User
from app.repositories.rbac_repo import SqlAlchemyRbacRepository


def bootstrap_admin() -> bool:
    """Create the first admin user from env vars if it does not already exist.

    Returns True if a new admin was created, False if the email already existed.
    """
    email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or os.environ.get("SEED_ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or os.environ.get("SEED_ADMIN_PASSWORD") or ""
    full_name = (os.environ.get("BOOTSTRAP_ADMIN_NAME") or os.environ.get("SEED_ADMIN_NAME") or "System Admin").strip()

    if not email:
        raise RuntimeError("BOOTSTRAP_ADMIN_EMAIL (or SEED_ADMIN_EMAIL) must be set")
    if not password or len(password) < 8:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD (or SEED_ADMIN_PASSWORD) must be at least 8 characters")

    with session_scope() as session:
        SqlAlchemyRbacRepository(session).ensure_seeded()
        existing = session.scalar(select(User).where(User.email == email))
        if existing is not None:
            print(f"[bootstrap_admin] user '{email}' already exists (role={existing.role}); skipping.")
            return False

        admin = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=Role.ADMIN.value,
            status=UserStatus.ACTIVE.value,
        )
        session.add(admin)
    print(f"[bootstrap_admin] created ADMIN account '{email}'.")
    return True


def main() -> int:
    try:
        bootstrap_admin()
        return 0
    except Exception as exc:
        print(f"[bootstrap_admin] ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
