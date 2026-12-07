"""SQLAlchemy repository for RBAC permissions and staff roles."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import PERMISSION_DEFINITIONS, STAFF_ROLE_DEFINITIONS
from app.models import Permission, StaffRole, StaffRolePermission


class SqlAlchemyRbacRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_role_by_id(self, role_id: str) -> Optional[StaffRole]:
        return self._session.scalar(
            select(StaffRole)
            .options(selectinload(StaffRole.role_permissions))
            .where(StaffRole.id == role_id)
        )

    def get_role_by_code(self, code: str) -> Optional[StaffRole]:
        return self._session.scalar(
            select(StaffRole)
            .options(selectinload(StaffRole.role_permissions))
            .where(StaffRole.code == code)
        )

    def list_roles(self) -> list[StaffRole]:
        return list(
            self._session.scalars(
                select(StaffRole)
                .options(selectinload(StaffRole.role_permissions))
                .order_by(StaffRole.code.asc())
            ).all()
        )

    def list_permissions(self) -> list[Permission]:
        return list(
            self._session.scalars(select(Permission).order_by(Permission.code.asc())).all()
        )

    def get_role_permission_codes(self, role_id: str) -> list[str]:
        rows = self._session.scalars(
            select(StaffRolePermission.permission_code).where(
                StaffRolePermission.staff_role_id == role_id
            )
        ).all()
        return sorted(str(c) for c in rows)

    def ensure_seeded(self) -> None:
        """Idempotently seed canonical permissions and staff roles."""
        for code, desc in PERMISSION_DEFINITIONS:
            perm = self._session.get(Permission, code)
            if perm is None:
                self._session.add(Permission(code=code, description=desc))
            elif perm.description != desc:
                perm.description = desc
        self._session.flush()

        for role_code, role_name, role_desc, perm_codes in STAFF_ROLE_DEFINITIONS:
            role = self._session.scalar(
                select(StaffRole).where(StaffRole.code == role_code)
            )
            if role is None:
                role = StaffRole(code=role_code, name=role_name, description=role_desc)
                self._session.add(role)
                self._session.flush()
            existing = set(
                self._session.scalars(
                    select(StaffRolePermission.permission_code).where(
                        StaffRolePermission.staff_role_id == role.id
                    )
                ).all()
            )
            for pcode in perm_codes:
                if pcode not in existing:
                    self._session.add(
                        StaffRolePermission(staff_role_id=role.id, permission_code=pcode)
                    )
        self._session.flush()
