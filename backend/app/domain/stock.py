"""Pure stock math and availability invariants (DB-free)."""
from __future__ import annotations

from app.core.errors import business_error


def available_for(on_hand: int, held: int) -> int:
    """Compute available stock as non-negative (on_hand - held)."""
    return max(0, on_hand - held)


def assert_available(on_hand: int, held: int, needed: int, variant_id: str) -> None:
    """Raise INSUFFICIENT_STOCK when available quantity is less than needed."""
    available = available_for(on_hand, held)
    if available < needed:
        raise business_error(
            "INSUFFICIENT_STOCK",
            "Không đủ hàng khả dụng cho đơn hàng",
            409,
            {"variant_id": variant_id, "available": available, "needed": needed},
        )


def assert_held_invariant(on_hand: int, held: int, variant_id: str = "") -> None:
    """Enforce DB CHECK-equivalent invariant: 0 <= held_qty <= on_hand_qty."""
    if held < 0 or held > on_hand:
        raise business_error(
            "STOCK_BELOW_RESERVED",
            "Vi phạm ràng buộc tồn kho (0 <= held_qty <= on_hand_qty)",
            409,
            {"variant_id": variant_id, "on_hand_qty": on_hand, "held_qty": held},
        )


def assert_adjustment_valid(on_hand: int, held: int, quantity_delta: int) -> int:
    """Validate manual stock adjustment delta and return new on_hand quantity."""
    if quantity_delta == 0:
        raise business_error("VALIDATION_ERROR", "quantity_delta không được bằng 0", 422)
    new_qty = on_hand + quantity_delta
    if new_qty < 0:
        raise business_error("STOCK_BELOW_RESERVED", "Không thể âm tồn kho", 409)
    if new_qty < held:
        raise business_error(
            "STOCK_BELOW_RESERVED",
            "Tồn mới thấp hơn số đang giữ",
            409,
            {"on_hand": on_hand, "held": held, "delta": quantity_delta},
        )
    return new_qty
