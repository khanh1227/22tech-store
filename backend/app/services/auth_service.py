"""Auth / refresh-token / lockout / verification / password-reset / profile / address service."""
from __future__ import annotations

from datetime import timedelta
from typing import Optional
import uuid

from app.core.config import get_settings
from app.core.enums import Role, TokenPurpose, UserStatus
from app.core.errors import business_error
from app.core.rbac import resolve_user_permissions
from app.core.security import (
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    issue_access_token,
    validate_password_policy,
    verify_password,
)
from app.core.time import ensure_utc, utcnow
from app.domain.shipping import normalize_province_code
from app.models import Address, LoginAttempt, RefreshToken, User, UserToken
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.outbox_service import (
    enqueue_reset_password_email,
    enqueue_verify_email,
)


def _issue_session_tokens(
    uow: UnitOfWorkProtocol,
    user: User,
    *,
    family_id: Optional[str] = None,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> tuple[str, int, str, RefreshToken]:
    settings = get_settings()
    now = utcnow()
    access_token = issue_access_token(
        user.id,
        user.role,
        user.status,
        token_version=user.token_version or 1,
    )
    raw_refresh = generate_opaque_token()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=family_id or str(uuid.uuid4()),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS),
        user_agent=(user_agent or "")[:255] or None,
        ip=(ip or "")[:64] or None,
    )
    uow.refresh_tokens.add(rt)
    return access_token, settings.JWT_ACCESS_TTL_MINUTES * 60, raw_refresh, rt


def _create_user_token(
    uow: UnitOfWorkProtocol,
    user_id: str,
    purpose: str,
    ttl_minutes: int,
) -> str:
    now = utcnow()
    uow.user_tokens.invalidate_active_for_user(user_id, purpose, now)
    raw = generate_opaque_token()
    uow.user_tokens.add(
        UserToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_opaque_token(raw),
            expires_at=now + timedelta(minutes=ttl_minutes),
        )
    )
    return raw


def register_customer(
    uow: UnitOfWorkProtocol,
    full_name: str,
    email: str,
    password: str,
    phone: Optional[str],
    *,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> tuple[User, str, int, str]:
    email_norm = email.strip().lower()
    validate_password_policy(password, email=email_norm)
    if uow.users.get_by_email(email_norm) is not None:
        raise business_error("CONFLICT", "Email đã được sử dụng", 409)

    user = User(
        full_name=full_name.strip(),
        email=email_norm,
        phone=phone,
        password_hash=hash_password(password),
        role=Role.CUSTOMER.value,
        status=UserStatus.ACTIVE.value,
        token_version=1,
    )
    uow.users.add(user)
    uow.flush()

    raw_verify = _create_user_token(
        uow, user.id, TokenPurpose.VERIFY_EMAIL.value, ttl_minutes=24 * 60
    )
    enqueue_verify_email(uow, user, raw_verify)
    access_token, expires_in, raw_refresh, _ = _issue_session_tokens(
        uow, user, user_agent=user_agent, ip=ip
    )
    uow.commit()
    return user, access_token, expires_in, raw_refresh


def login(
    uow: UnitOfWorkProtocol,
    email: str,
    password: str,
    *,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> tuple[User, str, int, str]:
    settings = get_settings()
    email_norm = email.strip().lower()
    now = utcnow()

    attempt_rec = uow.login_attempts.get_by_email(email_norm)
    if attempt_rec is not None and attempt_rec.locked_until is not None:
        if ensure_utc(attempt_rec.locked_until) > now:
            raise business_error(
                "ACCOUNT_TEMPORARILY_LOCKED",
                "Đăng nhập sai quá nhiều lần, vui lòng thử lại sau 15 phút",
                429,
            )
        attempt_rec.failed_count = 0
        attempt_rec.window_started_at = None
        attempt_rec.locked_until = None

    user = uow.users.get_by_email(email_norm)
    if user is None or not verify_password(password, user.password_hash):
        window_delta = timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        if attempt_rec is None:
            attempt_rec = LoginAttempt(
                email=email_norm,
                failed_count=1,
                window_started_at=now,
                locked_until=None,
            )
            uow.login_attempts.add(attempt_rec)
        else:
            ws = ensure_utc(attempt_rec.window_started_at)
            if ws is None or (ws + window_delta) <= now:
                attempt_rec.failed_count = 1
                attempt_rec.window_started_at = now
                attempt_rec.locked_until = None
            else:
                attempt_rec.failed_count += 1
        if attempt_rec.failed_count >= settings.LOGIN_MAX_ATTEMPTS:
            attempt_rec.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        uow.commit()
        raise business_error("UNAUTHORIZED", "Sai email hoặc mật khẩu", 401)

    if user.status != UserStatus.ACTIVE.value:
        raise business_error("ACCOUNT_LOCKED", "Tài khoản đã bị khóa", 403)

    if attempt_rec is not None:
        attempt_rec.failed_count = 0
        attempt_rec.window_started_at = None
        attempt_rec.locked_until = None

    access_token, expires_in, raw_refresh, _ = _issue_session_tokens(
        uow, user, user_agent=user_agent, ip=ip
    )
    uow.commit()
    return user, access_token, expires_in, raw_refresh


def refresh_session(
    uow: UnitOfWorkProtocol,
    raw_refresh_token: Optional[str],
    *,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> tuple[User, str, int, str]:
    if not raw_refresh_token:
        raise business_error("UNAUTHORIZED", "Thiếu refresh token", 401)
    token_hash = hash_opaque_token(raw_refresh_token)
    existing = uow.refresh_tokens.get_by_hash_with_lock(token_hash)
    if existing is None:
        raise business_error("UNAUTHORIZED", "Refresh token không hợp lệ", 401)

    now = utcnow()
    if existing.revoked_at is not None:
        # Token reuse detected: revoke the entire family immediately.
        uow.refresh_tokens.revoke_family(existing.family_id, now)
        uow.commit()
        raise business_error("UNAUTHORIZED", "Refresh token đã bị thu hồi", 401)

    if ensure_utc(existing.expires_at) <= now:
        existing.revoked_at = now
        uow.commit()
        raise business_error("UNAUTHORIZED", "Refresh token đã hết hạn", 401)

    user = uow.users.get_by_id(existing.user_id)
    if user is None:
        uow.refresh_tokens.revoke_family(existing.family_id, now)
        uow.commit()
        raise business_error("UNAUTHORIZED", "Tài khoản không tồn tại", 401)
    if user.status != UserStatus.ACTIVE.value:
        uow.refresh_tokens.revoke_family(existing.family_id, now)
        uow.commit()
        raise business_error("ACCOUNT_LOCKED", "Tài khoản đã bị khóa", 403)

    access_token, expires_in, new_raw_refresh, new_rt = _issue_session_tokens(
        uow,
        user,
        family_id=existing.family_id,
        user_agent=user_agent,
        ip=ip,
    )
    uow.flush()
    existing.revoked_at = now
    existing.replaced_by = new_rt.id
    uow.commit()
    return user, access_token, expires_in, new_raw_refresh


def logout_session(uow: UnitOfWorkProtocol, raw_refresh_token: Optional[str]) -> None:
    if not raw_refresh_token:
        return
    token_hash = hash_opaque_token(raw_refresh_token)
    existing = uow.refresh_tokens.get_by_hash_with_lock(token_hash)
    if existing is not None:
        uow.refresh_tokens.revoke_family(existing.family_id, utcnow())
        uow.commit()


def logout_all_sessions(uow: UnitOfWorkProtocol, user: User) -> None:
    now = utcnow()
    user.token_version = (user.token_version or 1) + 1
    uow.refresh_tokens.revoke_all_for_user(user.id, now)
    uow.commit()


def request_email_verification(uow: UnitOfWorkProtocol, user: User) -> None:
    if user.email_verified_at is not None:
        return
    raw_token = _create_user_token(
        uow, user.id, TokenPurpose.VERIFY_EMAIL.value, ttl_minutes=24 * 60
    )
    enqueue_verify_email(uow, user, raw_token)
    uow.commit()


def confirm_email_verification(uow: UnitOfWorkProtocol, raw_token: str) -> User:
    token_hash = hash_opaque_token(raw_token.strip())
    rec = uow.user_tokens.get_by_hash(token_hash, TokenPurpose.VERIFY_EMAIL.value)
    if rec is None or rec.used_at is not None:
        raise business_error("TOKEN_INVALID", "Liên kết xác minh không hợp lệ hoặc đã sử dụng", 400)
    now = utcnow()
    if ensure_utc(rec.expires_at) <= now:
        raise business_error("TOKEN_EXPIRED", "Liên kết xác minh đã hết hạn", 400)
    user = uow.users.get_by_id(rec.user_id)
    if user is None:
        raise business_error("TOKEN_INVALID", "Tài khoản không tồn tại", 400)
    rec.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
    uow.commit()
    return user


def request_password_reset(uow: UnitOfWorkProtocol, email: str) -> None:
    email_norm = email.strip().lower()
    user = uow.users.get_by_email(email_norm)
    if user is None or user.status != UserStatus.ACTIVE.value:
        return
    raw_token = _create_user_token(
        uow, user.id, TokenPurpose.RESET_PASSWORD.value, ttl_minutes=30
    )
    enqueue_reset_password_email(uow, user, raw_token)
    uow.commit()


def reset_password(uow: UnitOfWorkProtocol, raw_token: str, new_password: str) -> None:
    token_hash = hash_opaque_token(raw_token.strip())
    rec = uow.user_tokens.get_by_hash(token_hash, TokenPurpose.RESET_PASSWORD.value)
    if rec is None or rec.used_at is not None:
        raise business_error("TOKEN_INVALID", "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã sử dụng", 400)
    now = utcnow()
    if ensure_utc(rec.expires_at) <= now:
        raise business_error("TOKEN_EXPIRED", "Liên kết đặt lại mật khẩu đã hết hạn", 400)
    user = uow.users.get_by_id(rec.user_id)
    if user is None:
        raise business_error("TOKEN_INVALID", "Tài khoản không tồn tại", 400)

    validate_password_policy(new_password, email=user.email)
    user.password_hash = hash_password(new_password)
    user.token_version = (user.token_version or 1) + 1
    rec.used_at = now
    uow.refresh_tokens.revoke_all_for_user(user.id, now)

    attempt_rec = uow.login_attempts.get_by_email(user.email)
    if attempt_rec is not None:
        attempt_rec.failed_count = 0
        attempt_rec.window_started_at = None
        attempt_rec.locked_until = None
    uow.commit()


def change_password(
    uow: UnitOfWorkProtocol,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise business_error("UNAUTHORIZED", "Mật khẩu hiện tại không chính xác", 401)
    validate_password_policy(new_password, email=user.email)
    now = utcnow()
    user.password_hash = hash_password(new_password)
    user.token_version = (user.token_version or 1) + 1
    uow.refresh_tokens.revoke_all_for_user(user.id, now)
    uow.commit()


def update_profile(
    uow: UnitOfWorkProtocol,
    user: User,
    full_name: Optional[str],
    phone: Optional[str],
) -> User:
    if full_name is not None:
        user.full_name = full_name.strip()
    if phone is not None:
        user.phone = phone
    uow.commit()
    return user


def list_addresses(uow: UnitOfWorkProtocol, user: User) -> list[Address]:
    return list(uow.addresses.list_by_user(user.id))


def get_owned_address(uow: UnitOfWorkProtocol, user: User, address_id: str) -> Address:
    address = uow.addresses.get_by_id(address_id)
    if address is None or address.user_id != user.id:
        raise business_error("RESOURCE_NOT_OWNED", "Không tìm thấy địa chỉ", 404)
    return address


def build_user_out_dict(uow: UnitOfWorkProtocol, user: User) -> dict:
    role_code, perms = resolve_user_permissions(uow, user)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "staff_role_id": getattr(user, "staff_role_id", None),
        "staff_role_code": role_code,
        "permissions": perms,
        "status": user.status,
        "email_verified_at": user.email_verified_at,
    }


def create_address(uow: UnitOfWorkProtocol, user: User, data) -> Address:
    is_default = bool(data.is_default)
    if is_default:
        uow.addresses.clear_default_for_user(user.id)
    address = Address(
        user_id=user.id,
        recipient_name=data.recipient_name,
        phone=data.phone,
        full_address=data.full_address,
        province_code=normalize_province_code(getattr(data, "province_code", None)),
        is_default=is_default,
    )
    uow.addresses.add(address)
    uow.commit()
    return address


def update_address(uow: UnitOfWorkProtocol, user: User, address_id: str, data) -> Address:
    address = get_owned_address(uow, user, address_id)
    if data.recipient_name is not None:
        address.recipient_name = data.recipient_name
    if data.phone is not None:
        address.phone = data.phone
    if data.full_address is not None:
        address.full_address = data.full_address
    if getattr(data, "province_code", None) is not None or (
        hasattr(data, "model_fields_set") and "province_code" in data.model_fields_set
    ):
        address.province_code = normalize_province_code(data.province_code)
    if data.is_default is not None:
        if data.is_default:
            uow.addresses.clear_default_for_user(address.user_id)
        address.is_default = data.is_default
    uow.commit()
    return address


def delete_address(uow: UnitOfWorkProtocol, user: User, address_id: str) -> None:
    address = get_owned_address(uow, user, address_id)
    uow.addresses.delete(address)
    uow.commit()
