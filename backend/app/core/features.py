"""Feature gates shared by HTTP dependencies and business operations."""
from collections.abc import Callable
from typing import Literal

from app.core.config import get_settings
from app.core.enums import PaymentMethod
from app.core.errors import business_error

FeatureFlag = Literal["FEATURE_COUNTER_SALE", "FEATURE_PAY_AT_STORE"]
DISABLED_MESSAGE = "Chức năng này chưa hỗ trợ trong phiên bản hiện tại"


def ensure_feature_enabled(flag: FeatureFlag, *, status_code: int = 403) -> None:
    if not getattr(get_settings(), flag):
        raise business_error("FEATURE_DISABLED", DISABLED_MESSAGE, status_code)


def require_feature(flag: FeatureFlag) -> Callable[[], None]:
    def check() -> None:
        ensure_feature_enabled(flag)

    return check


def validate_checkout_payment(payment_method: str | None) -> None:
    if payment_method == PaymentMethod.STORE.value:
        ensure_feature_enabled("FEATURE_PAY_AT_STORE", status_code=422)
