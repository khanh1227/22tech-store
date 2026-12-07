"""Auth / refresh / verification / password-reset / profile / address endpoints (docs/05 §2)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.auth import CurrentUser
from app.core.config import get_settings
from app.core.network import get_client_ip
from app.core.rate_limit import (
    rate_limit_forgot_password,
    rate_limit_login,
    rate_limit_register,
)
from app.core.rbac import require_customer
from app.repositories.uow import UoW
from app.schemas import (
    AddressInput,
    AddressListOut,
    AddressOut,
    AddressPatch,
    AuthLogin,
    AuthRegister,
    AuthRegisterOut,
    AuthTokenOut,
    MessageOut,
    PasswordChangeRequest,
    PasswordForgotRequest,
    PasswordResetRequest,
    ProfilePatch,
    UserOut,
    VerifyEmailConfirmRequest,
)
from app.services import auth_service

router = APIRouter()

_REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    is_prod = settings.APP_ENV.strip().lower() == "production"
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.REFRESH_TOKEN_TTL_DAYS * 86400,
        path=_REFRESH_COOKIE_PATH,
        httponly=True,
        secure=is_prod,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    is_prod = settings.APP_ENV.strip().lower() == "production"
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=_REFRESH_COOKIE_PATH,
        httponly=True,
        secure=is_prod,
        samesite="strict",
    )


@router.post(
    "/auth/register",
    response_model=AuthRegisterOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_register)],
)
def register(payload: AuthRegister, request: Request, response: Response, uow: UoW):
    user, access_token, expires_in, raw_refresh = auth_service.register_customer(
        uow,
        payload.full_name,
        payload.email,
        payload.password,
        payload.phone,
        user_agent=request.headers.get("user-agent"),
        ip=get_client_ip(request),
    )
    _set_refresh_cookie(response, raw_refresh)
    base = UserOut.model_validate(auth_service.build_user_out_dict(uow, user))
    return AuthRegisterOut(
        **base.model_dump(),
        access_token=access_token,
        expires_in=expires_in,
    )


@router.post(
    "/auth/login",
    response_model=AuthTokenOut,
    dependencies=[Depends(rate_limit_login)],
)
def login(payload: AuthLogin, request: Request, response: Response, uow: UoW):
    user, token, expires_in, raw_refresh = auth_service.login(
        uow,
        payload.email,
        payload.password,
        user_agent=request.headers.get("user-agent"),
        ip=get_client_ip(request),
    )
    _set_refresh_cookie(response, raw_refresh)
    return AuthTokenOut(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(auth_service.build_user_out_dict(uow, user)),
    )


@router.post("/auth/refresh", response_model=AuthTokenOut)
def refresh(request: Request, response: Response, uow: UoW):
    cookie_name = get_settings().REFRESH_COOKIE_NAME
    raw_rt = request.cookies.get(cookie_name)
    try:
        user, token, expires_in, new_rt = auth_service.refresh_session(
            uow,
            raw_rt,
            user_agent=request.headers.get("user-agent"),
            ip=get_client_ip(request),
        )
    except Exception:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, new_rt)
    return AuthTokenOut(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(auth_service.build_user_out_dict(uow, user)),
    )


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser, uow: UoW):
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, user))


@router.get("/me", response_model=UserOut)
def me_alias(user: CurrentUser, uow: UoW):
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, user))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, uow: UoW):
    cookie_name = get_settings().REFRESH_COOKIE_NAME
    auth_service.logout_session(uow, request.cookies.get(cookie_name))
    _clear_refresh_cookie(response)
    return None


@router.post("/auth/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(response: Response, user: CurrentUser, uow: UoW):
    auth_service.logout_all_sessions(uow, user)
    _clear_refresh_cookie(response)
    return None


@router.post(
    "/auth/verify-email/request",
    response_model=MessageOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_verify_email(user: CurrentUser, uow: UoW):
    auth_service.request_email_verification(uow, user)
    return MessageOut(message="Nếu email chưa xác minh, liên kết xác minh đã được gửi")


@router.post("/auth/verify-email/confirm", response_model=UserOut)
def confirm_verify_email(payload: VerifyEmailConfirmRequest, uow: UoW):
    user = auth_service.confirm_email_verification(uow, payload.token)
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, user))


@router.post(
    "/auth/password/forgot",
    response_model=MessageOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_forgot_password)],
)
def forgot_password(payload: PasswordForgotRequest, uow: UoW):
    auth_service.request_password_reset(uow, payload.email)
    return MessageOut(message="Nếu tài khoản tồn tại, hướng dẫn đặt lại mật khẩu đã được gửi")


@router.post("/auth/password/reset", response_model=MessageOut)
def reset_password(payload: PasswordResetRequest, uow: UoW):
    auth_service.reset_password(uow, payload.token, payload.new_password)
    return MessageOut(message="Đặt lại mật khẩu thành công")


@router.post("/me/password", response_model=MessageOut)
def change_password(payload: PasswordChangeRequest, response: Response, user: CurrentUser, uow: UoW):
    auth_service.change_password(uow, user, payload.current_password, payload.new_password)
    _clear_refresh_cookie(response)
    return MessageOut(message="Đổi mật khẩu thành công")


@router.patch("/me", response_model=UserOut)
def patch_me(payload: ProfilePatch, user: CurrentUser, uow: UoW):
    updated = auth_service.update_profile(uow, user, payload.full_name, payload.phone)
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, updated))


@router.get("/me/addresses", response_model=AddressListOut)
def list_addresses(user: CurrentUser, uow: UoW):
    require_customer(user)
    addresses = auth_service.list_addresses(uow, user)
    return AddressListOut(items=[AddressOut.model_validate(a) for a in addresses])


@router.post("/me/addresses", response_model=AddressOut, status_code=status.HTTP_201_CREATED)
def create_address(payload: AddressInput, user: CurrentUser, uow: UoW):
    require_customer(user)
    return auth_service.create_address(uow, user, payload)


@router.patch("/me/addresses/{address_id}", response_model=AddressOut)
def update_address(address_id: str, payload: AddressPatch, user: CurrentUser, uow: UoW):
    require_customer(user)
    return auth_service.update_address(uow, user, address_id, payload)


@router.get("/me/addresses/{address_id}", response_model=AddressOut)
def get_my_address(address_id: str, user: CurrentUser, uow: UoW):
    require_customer(user)
    return auth_service.get_owned_address(uow, user, address_id)


@router.delete("/me/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_address(address_id: str, user: CurrentUser, uow: UoW):
    require_customer(user)
    auth_service.delete_address(uow, user, address_id)
    return None
