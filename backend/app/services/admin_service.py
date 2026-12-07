"""Admin user management, error logs, and audit query service (docs/05 §7)."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional

from app.core.enums import Role, UserStatus
from app.core.errors import business_error
from app.core.security import hash_password
from app.models import AuditEvent, ErrorLog, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit


def _parse_date_boundary(raw: Optional[str], *, end_of_day: bool) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        parsed_date = date.fromisoformat(text[:10])
    except ValueError as exc:
        raise business_error("VALIDATION_ERROR", f"Định dạng ngày không hợp lệ: {raw}", 422) from exc
    boundary_time = time(23, 59, 59, 999999) if end_of_day else time.min
    return datetime.combine(parsed_date, boundary_time, tzinfo=timezone.utc)


def list_users(
    uow: UnitOfWorkProtocol,
    *,
    role: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[User], int]:
    items, total = uow.users.list_paginated(role=role, status=status, search=search, page=page, page_size=page_size)
    return list(items), total


def _validate_staff_role_assignment(
    uow: UnitOfWorkProtocol, *, role: str, staff_role_id: Optional[str]
) -> Optional[str]:
    if not staff_role_id:
        return None
    if role != Role.STAFF.value:
        raise business_error(
            "VALIDATION_ERROR",
            "Chỉ tài khoản vai trò STAFF mới được gán nhóm quyền nhân viên",
            422,
        )
    staff_role = uow.rbac.get_role_by_id(staff_role_id)
    if staff_role is None:
        raise business_error("NOT_FOUND", "Không tìm thấy nhóm quyền nhân viên", 404)
    return staff_role.id


def create_user(
    uow: UnitOfWorkProtocol,
    *,
    full_name: str,
    email: str,
    password: str,
    role: str,
    phone: Optional[str] = None,
    staff_role_id: Optional[str] = None,
    actor: Optional[User] = None,
) -> User:
    from app.core.security import validate_password_policy

    email_norm = email.strip().lower()
    validate_password_policy(password, email=email_norm)
    if uow.users.get_by_email(email_norm) is not None:
        raise business_error("CONFLICT", "Email đã tồn tại", 409)
    resolved_staff_role_id = _validate_staff_role_assignment(
        uow, role=role, staff_role_id=staff_role_id
    )
    new_user = User(
        full_name=full_name.strip(),
        email=email_norm,
        phone=phone,
        password_hash=hash_password(password),
        role=role,
        staff_role_id=resolved_staff_role_id,
        status=UserStatus.ACTIVE.value,
    )
    uow.users.add(new_user)
    uow.flush()
    audit(
        uow,
        actor,
        "USER_CREATE",
        ("User", new_user.id),
        None,
        {
            "email": new_user.email,
            "role": new_user.role,
            "staff_role_id": new_user.staff_role_id,
            "status": new_user.status,
        },
    )
    if resolved_staff_role_id is not None:
        audit(
            uow,
            actor,
            "USER_ROLE_ASSIGN",
            ("User", new_user.id),
            {"staff_role_id": None},
            {"staff_role_id": resolved_staff_role_id},
        )
    uow.commit()
    return new_user


def update_user(
    uow: UnitOfWorkProtocol,
    user_id: str,
    *,
    full_name: Optional[str] = None,
    phone: Optional[str] = None,
    status: Optional[str] = None,
    role: Optional[str] = None,
    staff_role_id: Optional[str] = None,
    set_staff_role_id: bool = False,
    actor: Optional[User] = None,
) -> User:
    target = uow.users.get_by_id(user_id)
    if target is None:
        raise business_error("NOT_FOUND", "Không tìm thấy người dùng", 404)

    if actor is not None and target.id == actor.id and status == UserStatus.LOCKED.value:
        raise business_error("CONFLICT", "Không thể tự khóa tài khoản của chính mình", 409)

    is_demoting_or_locking_admin = target.role == Role.ADMIN.value and target.status == UserStatus.ACTIVE.value and (
        (status is not None and status != UserStatus.ACTIVE.value)
        or (role is not None and role != Role.ADMIN.value)
    )
    if is_demoting_or_locking_admin:
        active_admins, _ = uow.users.list_paginated(
            role=Role.ADMIN.value, status=UserStatus.ACTIVE.value, page=1, page_size=5
        )
        if len(active_admins) <= 1:
            raise business_error("LAST_ADMIN", "Không thể khóa hoặc hạ quyền quản trị viên hoạt động cuối cùng", 409)

    next_role = role if role is not None else target.role
    resolved_staff_role_id = target.staff_role_id
    if set_staff_role_id:
        resolved_staff_role_id = _validate_staff_role_assignment(
            uow, role=next_role, staff_role_id=staff_role_id
        )

    before = {
        "full_name": target.full_name,
        "phone": target.phone,
        "status": target.status,
        "role": target.role,
        "staff_role_id": target.staff_role_id,
    }
    if full_name is not None:
        target.full_name = full_name.strip()
    if phone is not None:
        target.phone = phone
    if role is not None:
        target.role = role
    if set_staff_role_id:
        target.staff_role_id = resolved_staff_role_id
    if status is not None:
        if status == UserStatus.LOCKED.value and target.status != UserStatus.LOCKED.value:
            target.token_version = (target.token_version or 1) + 1
        target.status = status

    after = {
        "full_name": target.full_name,
        "phone": target.phone,
        "status": target.status,
        "role": target.role,
        "staff_role_id": target.staff_role_id,
    }
    if before != after:
        if before["staff_role_id"] != after["staff_role_id"]:
            audit(
                uow,
                actor,
                "USER_ROLE_ASSIGN",
                ("User", target.id),
                {"staff_role_id": before["staff_role_id"]},
                {"staff_role_id": after["staff_role_id"]},
            )
        if (
            before["full_name"] != after["full_name"]
            or before["phone"] != after["phone"]
            or before["status"] != after["status"]
            or before["role"] != after["role"]
        ):
            action = (
                "USER_LOCK"
                if (status == UserStatus.LOCKED.value and before["status"] != status)
                else "USER_UPDATE"
            )
            audit(uow, actor, action, ("User", target.id), before, after)
    uow.commit()
    return target


def list_roles_and_permissions(uow: UnitOfWorkProtocol) -> dict:
    roles = uow.rbac.list_roles()
    perms = uow.rbac.list_permissions()
    role_items = [
        {
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "description": r.description,
            "permissions": sorted(rp.permission_code for rp in r.role_permissions),
        }
        for r in roles
    ]
    return {"roles": role_items, "permissions": perms}


def list_error_logs(
    uow: UnitOfWorkProtocol,
    *,
    level: Optional[str] = None,
    error_code: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ErrorLog], int]:
    items, total = uow.error_logs.list_paginated(
        level=level, error_code=error_code, page=page, page_size=page_size
    )
    return list(items), total


def list_audit_events(
    uow: UnitOfWorkProtocol,
    *,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    action: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AuditEvent], int]:
    from_dt = _parse_date_boundary(from_date, end_of_day=False)
    to_dt = _parse_date_boundary(to_date, end_of_day=True)
    items, total = uow.audit_events.list_paginated(
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        action=action,
        from_dt=from_dt,
        to_dt=to_dt,
        page=page,
        page_size=page_size,
    )
    return list(items), total
