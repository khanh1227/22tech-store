"""RBAC helpers, permission resolution, and FastAPI route/router dependencies."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional, Union

from app.core.auth import CurrentUser
from app.core.enums import Role
from app.core.errors import business_error
from app.core.permissions import ALL_PERMISSION_CODES, STAFF_ROLE_PERMISSIONS_MAP
from app.models import User
from app.repositories.uow import UoW

if TYPE_CHECKING:
    from app.repositories.interfaces import UnitOfWorkProtocol


def resolve_user_permissions(
    uow: "UnitOfWorkProtocol", user: User
) -> tuple[Optional[str], list[str]]:
    """Return (staff_role_code, sorted permission codes) for a user.

    - ADMIN implicitly receives all permissions.
    - STAFF with staff_role_id receives permissions from DB.
    - STAFF without staff_role_id is treated as MANAGER for backward compatibility.
    - CUSTOMER has no staff/admin permissions.
    """
    if user.role == Role.ADMIN.value:
        return None, sorted(ALL_PERMISSION_CODES)

    if user.role != Role.STAFF.value:
        return None, []

    staff_role_id = getattr(user, "staff_role_id", None)
    if staff_role_id:
        role_obj = uow.rbac.get_role_by_id(staff_role_id)
        if role_obj is None:
            return None, []
        db_perms = uow.rbac.get_role_permission_codes(role_obj.id)
        return role_obj.code, sorted(db_perms)

    # Compatibility mode: STAFF without staff_role_id acts as MANAGER.
    mgr_role = uow.rbac.get_role_by_code("MANAGER")
    if mgr_role is not None:
        db_perms = uow.rbac.get_role_permission_codes(mgr_role.id)
        return "MANAGER", sorted(db_perms)
    return "MANAGER", sorted(STAFF_ROLE_PERMISSIONS_MAP["MANAGER"])


def require_role(user: User, allowed: tuple[str, ...]) -> None:
    if user.role not in allowed:
        raise business_error("FORBIDDEN", "Không đủ quyền cho thao tác này", 403)


def require_customer(user: User) -> None:
    require_role(user, (Role.CUSTOMER.value,))


def require_staff_or_admin(user: User) -> None:
    require_role(user, (Role.STAFF.value, Role.ADMIN.value))


def require_admin(user: User) -> None:
    require_role(user, (Role.ADMIN.value,))


def require_roles(*allowed: Union[Role, str]) -> Callable[[CurrentUser], User]:
    """Build a FastAPI router/route dependency enforcing allowed roles."""
    allowed_values = tuple(r.value if isinstance(r, Role) else r for r in allowed)

    def _dependency(user: CurrentUser) -> User:
        require_role(user, allowed_values)
        return user

    _dependency._rbac_roles = allowed_values  # type: ignore[attr-defined]
    return _dependency


def require_permission(code: str) -> Callable[[CurrentUser, UoW], User]:
    """Build a FastAPI route dependency enforcing a granular permission code."""

    def _dependency(user: CurrentUser, uow: UoW) -> User:
        if user.role == Role.ADMIN.value:
            return user
        if user.role != Role.STAFF.value:
            raise business_error("FORBIDDEN", "Không đủ quyền cho thao tác này", 403)
        _, perms = resolve_user_permissions(uow, user)
        if code not in perms:
            raise business_error("FORBIDDEN", "Không đủ quyền cho thao tác này", 403)
        return user

    _dependency._rbac_permission = code  # type: ignore[attr-defined]
    return _dependency
