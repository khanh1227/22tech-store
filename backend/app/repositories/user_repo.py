"""SQLAlchemy repositories for users and customer addresses."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.models import Address, User
from app.repositories._helpers import paginate_scalars


class SqlAlchemyUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: str) -> Optional[User]:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        return self._session.scalar(select(User).where(User.email == email))

    def list_paginated(
        self,
        *,
        role: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[User], int]:
        stmt = select(User)
        if role:
            stmt = stmt.where(User.role == role)
        if status:
            stmt = stmt.where(User.status == status)
        if search and (term := search.strip()):
            stmt = stmt.where(or_(
                User.full_name.icontains(term, autoescape=True),
                User.email.icontains(term, autoescape=True),
                User.phone.icontains(term, autoescape=True),
            ))
        stmt = stmt.order_by(User.created_at.desc(), User.id.asc())
        return paginate_scalars(self._session, stmt, page, page_size)

    def add(self, user: User) -> User:
        self._session.add(user)
        return user


class SqlAlchemyAddressRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_by_user(self, user_id: str) -> list[Address]:
        return list(
            self._session.scalars(
                select(Address).where(Address.user_id == user_id).order_by(Address.created_at.asc())
            ).all()
        )

    def get_by_id(self, address_id: str) -> Optional[Address]:
        return self._session.get(Address, address_id)

    def clear_default_for_user(self, user_id: str) -> None:
        self._session.execute(
            update(Address)
            .where(Address.user_id == user_id, Address.is_default.is_(True))
            .values(is_default=False)
        )

    def add(self, address: Address) -> Address:
        self._session.add(address)
        return address

    def delete(self, address: Address) -> None:
        self._session.delete(address)
