"""Password hashing (Argon2 via argon2-cffi), password policy, JWT and opaque token helpers."""
from __future__ import annotations

from datetime import timedelta
import hashlib
import secrets
from typing import Any, Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import business_error
from app.core.time import utcnow

_ph = PasswordHasher()

# Keep alias for backwards compatibility with callers importing now_utc.
now_utc = utcnow


def validate_password_policy(password: str, *, email: Optional[str] = None) -> None:
    """Enforce P1.6 password policy: >=10 chars, >=1 letter, >=1 digit, != email."""
    if len(password) < 10:
        raise business_error(
            "VALIDATION_ERROR",
            "Mật khẩu phải có ít nhất 10 ký tự",
            422,
        )
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise business_error(
            "VALIDATION_ERROR",
            "Mật khẩu phải chứa ít nhất 1 chữ cái và 1 chữ số",
            422,
        )
    if email and password.strip().lower() == email.strip().lower():
        raise business_error(
            "VALIDATION_ERROR",
            "Mật khẩu không được trùng với email",
            422,
        )


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, plain)
    except VerifyMismatchError:
        return False


def generate_opaque_token() -> str:
    """Generate a URL-safe 256-bit random token."""
    return secrets.token_urlsafe(32)


def hash_opaque_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for storing opaque tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_access_token(
    subject: str,
    role: str,
    status: str,
    token_version: int = 1,
) -> str:
    settings = get_settings()
    issued_at = utcnow()
    exp = issued_at + timedelta(minutes=settings.JWT_ACCESS_TTL_MINUTES)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "status": status,
        "tv": token_version,
        "exp": int(exp.timestamp()),
        "iat": int(issued_at.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    """Return claims dict, or None if token is invalid/expired (never raises)."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_exp": True},
        )
    except jwt.PyJWTError:
        return None
