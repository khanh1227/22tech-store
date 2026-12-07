"""SQLAlchemy repositories for refresh tokens, login attempts, and user verification/reset tokens."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import LoginAttempt, RefreshToken, UserToken


class SqlAlchemyRefreshTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: RefreshToken) -> RefreshToken:
        self._session.add(token)
        return token

    def get_by_hash(self, token_hash: str) -> Optional[RefreshToken]:
        return self._session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    def get_by_hash_with_lock(self, token_hash: str) -> Optional[RefreshToken]:
        return self._session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )

    def revoke_family(self, family_id: str, revoked_at: datetime) -> None:
        self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )

    def revoke_all_for_user(self, user_id: str, revoked_at: datetime) -> None:
        self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )


class SqlAlchemyLoginAttemptRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_email(self, email: str) -> Optional[LoginAttempt]:
        return self._session.scalar(select(LoginAttempt).where(LoginAttempt.email == email))

    def add(self, attempt: LoginAttempt) -> LoginAttempt:
        self._session.add(attempt)
        return attempt


class SqlAlchemyUserTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: UserToken) -> UserToken:
        self._session.add(token)
        return token

    def get_by_hash(self, token_hash: str, purpose: str) -> Optional[UserToken]:
        return self._session.scalar(
            select(UserToken).where(
                UserToken.token_hash == token_hash,
                UserToken.purpose == purpose,
            )
        )

    def invalidate_active_for_user(self, user_id: str, purpose: str, used_at: datetime) -> None:
        self._session.execute(
            update(UserToken)
            .where(
                UserToken.user_id == user_id,
                UserToken.purpose == purpose,
                UserToken.used_at.is_(None),
            )
            .values(used_at=used_at)
        )
