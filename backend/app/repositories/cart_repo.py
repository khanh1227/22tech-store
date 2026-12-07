"""SQLAlchemy repository for shopping carts and cart items."""
from __future__ import annotations

from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Cart, CartItem


class SqlAlchemyCartRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_user(self, user_id: str) -> Optional[Cart]:
        return self._session.scalar(select(Cart).where(Cart.user_id == user_id))

    def get_by_user_with_lock(self, user_id: str) -> Optional[Cart]:
        return self._session.scalar(
            select(Cart).where(Cart.user_id == user_id).with_for_update()
        )

    def get_or_create(self, user_id: str) -> Cart:
        cart = self.get_by_user(user_id)
        if cart is None:
            cart = Cart(user_id=user_id)
            self._session.add(cart)
            self._session.flush()
        return cart

    def list_items(self, cart_id: str) -> list[CartItem]:
        return list(
            self._session.scalars(
                select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.variant_id)
            ).all()
        )

    def get_item_by_id(self, item_id: str) -> Optional[CartItem]:
        return self._session.get(CartItem, item_id)

    def get_item_by_variant(self, cart_id: str, variant_id: str) -> Optional[CartItem]:
        return self._session.scalar(
            select(CartItem).where(CartItem.cart_id == cart_id, CartItem.variant_id == variant_id)
        )

    def add_item(self, item: CartItem) -> CartItem:
        self._session.add(item)
        return item

    def delete_item(self, item: CartItem) -> None:
        self._session.delete(item)

    def delete_items_by_ids(self, cart_id: str, item_ids: Iterable[str]) -> None:
        id_set = set(item_ids)
        if not id_set:
            return
        for item in self.list_items(cart_id):
            if item.id in id_set:
                self._session.delete(item)
        self._session.flush()

    def clear_items(self, cart_id: str) -> None:
        for item in self.list_items(cart_id):
            self._session.delete(item)
        self._session.flush()
