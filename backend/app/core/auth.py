"""FastAPI dependency: resolve the current authenticated user from a JWT.

Implements docs/03 §6 + P1.5: user status and token_version are re-checked on every request from DB.
"""
from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.enums import UserStatus
from app.core.errors import business_error
from app.core.security import decode_access_token
from app.models import User
from app.repositories.uow import UoW

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)],
    uow: UoW,
) -> User:
    if credentials is None or not credentials.credentials:
        raise business_error("UNAUTHORIZED", "Thiếu token xác thực", 401)
    claims = decode_access_token(credentials.credentials)
    if claims is None:
        raise business_error("UNAUTHORIZED", "Token không hợp lệ hoặc hết hạn", 401)
    user_id = claims.get("sub")
    if not user_id:
        raise business_error("UNAUTHORIZED", "Token không hợp lệ", 401)
    user = uow.users.get_by_id(str(user_id))
    if user is None:
        raise business_error("UNAUTHORIZED", "Tài khoản không tồn tại", 401)
    if user.status != UserStatus.ACTIVE.value:
        raise business_error("ACCOUNT_LOCKED", "Tài khoản đã bị khóa", 403)
    if claims.get("tv") != user.token_version:
        raise business_error("UNAUTHORIZED", "Phiên đăng nhập đã hết hiệu lực", 401)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
