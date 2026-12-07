"""Create a small batch of COD demo orders on an empty local MySQL demo database."""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import engine
from app.core.enums import Fulfillment, ItemStatus, PaymentMethod, Role, UserStatus
from app.core.errors import AppError
from app.models import Inventory, Order, Product, ProductVariant, User
from app.repositories.uow import SqlAlchemyUnitOfWork
from app.schemas import AddressInput
from app.services import auth_service, cart_service, inventory_service, order_service, staff_service

DEMO_CUSTOMER_EMAIL = "customer@httt01.dev"
ORDER_COUNT = 3


def create_demo_orders(session: Session, staff_email: str) -> list[tuple[str, int, int]]:
    uow = SqlAlchemyUnitOfWork(session)
    customer = session.scalar(select(User).where(User.email == DEMO_CUSTOMER_EMAIL).with_for_update())
    if not customer or customer.role != Role.CUSTOMER.value or customer.status != UserStatus.ACTIVE.value:
        raise ValueError("Cần tài khoản khách hàng mẫu đang hoạt động.")

    if session.scalar(select(Order.id).limit(1)) is not None:
        return []

    baseline = inventory_service.revenue_report(uow, None, None)
    if baseline["completed_paid_orders"] != 0 or baseline["total_revenue_vnd"] != 0:
        raise ValueError("Báo cáo vẫn có số liệu cũ dù cơ sở dữ liệu không có đơn hàng.")

    staff = uow.users.get_by_email(staff_email)
    if not staff or staff.role != Role.STAFF.value or staff.status != UserStatus.ACTIVE.value:
        raise ValueError("Cần tài khoản nhân viên mẫu đang hoạt động.")
    cart = uow.carts.get_by_user_with_lock(customer.id)
    if cart and uow.carts.list_items(cart.id):
        raise ValueError("Giỏ hàng mẫu đang có sản phẩm.")

    variant_ids = session.scalars(
        select(ProductVariant.id)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Inventory, Inventory.variant_id == ProductVariant.id)
        .where(
            Product.status == ItemStatus.ACTIVE.value,
            ProductVariant.status == ItemStatus.ACTIVE.value,
            ProductVariant.price_vnd > 0,
            Inventory.on_hand_qty > Inventory.held_qty,
        )
        .order_by(ProductVariant.price_vnd, ProductVariant.sku)
        .limit(ORDER_COUNT)
    ).all()
    if len(variant_ids) != ORDER_COUNT:
        raise ValueError("Cần ít nhất ba phiên bản còn hàng để tạo đơn mẫu.")

    address = auth_service.create_address(
        uow, customer,
        AddressInput(recipient_name="Khách hàng mẫu", phone="0000000000", full_address="Địa chỉ giao hàng giả lập"),
    )
    results: list[tuple[str, int, int]] = []
    running_total = 0
    for number, variant_id in enumerate(variant_ids, start=1):
        cart_service.add_item(uow, customer, variant_id, 1)
        order, _ = order_service.create_online_order(
            uow, customer, Fulfillment.DELIVERY.value, PaymentMethod.COD.value, address.id,
        )
        staff_service.dispatch_order(
            uow, order.id, staff, carrier="Giao hàng giả lập", tracking_code=f"DEMO-COD-{number}",
        )
        order = staff_service.complete_order(uow, order.id, staff, payment_collected=True)
        running_total += order.total_amount_vnd
        report = inventory_service.revenue_report(uow, None, None)
        if report["completed_paid_orders"] != number or report["total_revenue_vnd"] != running_total:
            raise ValueError("Doanh thu báo cáo lệch với tổng các đơn vừa hoàn tất.")
        results.append((order.order_code, order.total_amount_vnd, running_total))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Chạy thử toàn bộ luồng rồi hoàn tác giao dịch.")
    args = parser.parse_args()
    settings = get_settings()
    if (
        engine is None
        or engine.url.get_backend_name() != "mysql"
        or engine.url.host not in {"localhost", "127.0.0.1", "::1"}
        or (engine.url.database or "").lower() != "httt01"
        or settings.APP_ENV.strip().lower() == "production"
        or settings.EMAIL_BACKEND.strip().lower() != "console"
    ):
        print("Lệnh chỉ chạy trên MySQL htTT01 local ở môi trường demo với email console.", file=sys.stderr)
        return 1

    try:
        with engine.connect() as connection, connection.begin() as transaction:
            # Keep service-level commits inside one transaction for the entire demo batch.
            with Session(bind=connection, join_transaction_mode="rollback_only", expire_on_commit=False) as session:
                orders = create_demo_orders(session, settings.SEED_STAFF_EMAIL)
            if args.dry_run:
                transaction.rollback()
    except (AppError, ValueError) as exc:
        print(f"Không thể tạo đơn mẫu. {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Không thể tạo đơn mẫu ({type(exc).__name__}).", file=sys.stderr)
        return 1

    if not orders:
        print("Cơ sở dữ liệu đã có đơn hàng. Không tạo thêm đơn mẫu.")
        return 0
    print("Chạy thử, giao dịch đã được hoàn tác." if args.dry_run else "Đã lưu các đơn COD mẫu.")
    print("Doanh thu ban đầu: 0 ₫")
    for code, amount, total in orders:
        print(f"{code}: +{amount:,} ₫ → {total:,} ₫")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
