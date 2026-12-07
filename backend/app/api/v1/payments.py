"""Payment + VNPAY gateway endpoints (docs/05 §5)."""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Request, status
from fastapi.responses import RedirectResponse

from app.core.auth import CurrentUser
from app.core.config import get_settings
from app.core.errors import business_error
from app.core.network import get_client_ip
from app.core.rbac import require_customer
from app.integrations.vnpay import GatewayConfigurationError, SimulatedGateway, get_gateway
from app.repositories.uow import UoW
from app.schemas import PaymentAttemptOut, PaymentAttemptStart, PaymentOut, PaymentOverview
from app.schemas.orders import SimulatedPaymentResult
from app.services import payment_service

router = APIRouter()


@router.post(
    "/orders/{order_id}/payments/sandbox-attempts",
    response_model=PaymentAttemptStart,
    status_code=status.HTTP_201_CREATED,
)
def start_sandbox(order_id: str, request: Request, user: CurrentUser, uow: UoW):
    require_customer(user)
    attempt, url, deadline = payment_service.start_sandbox_attempt(
        uow, user, order_id, get_gateway(), client_ip=get_client_ip(request)
    )
    expires_at = deadline.isoformat() if deadline else None
    return PaymentAttemptStart(attempt_id=attempt.id, payment_url=url, expires_at=expires_at)


@router.get("/orders/{order_id}/payments", response_model=PaymentOverview)
def get_payment(order_id: str, user: CurrentUser, uow: UoW):
    require_customer(user)
    payment, attempts = payment_service.get_payment_overview(uow, user, order_id)
    return PaymentOverview(
        payment=PaymentOut.model_validate(payment),
        attempts=[PaymentAttemptOut.model_validate(a) for a in attempts],
    )


@router.post(
    "/orders/{order_id}/payments/simulated-attempts/{attempt_id}/result",
    status_code=status.HTTP_204_NO_CONTENT,
)
def submit_simulated_result(
    order_id: str, attempt_id: str, payload: SimulatedPaymentResult, user: CurrentUser, uow: UoW,
) -> None:
    require_customer(user)
    try:
        gateway = get_gateway()
    except GatewayConfigurationError:
        gateway = None
    if not isinstance(gateway, SimulatedGateway):
        raise business_error("NOT_FOUND", "Giả lập thanh toán chưa được bật", 404)
    payment_service.complete_simulated_attempt(uow, user, order_id, attempt_id, payload.outcome, gateway)


@router.get("/payments/vnpay/return")
def vnpay_return(request: Request, uow: UoW):
    """Browser return: redirect to frontend payment-result; never mutates PAID."""
    settings = get_settings()
    params = payment_service.process_vnpay_return(uow, dict(request.query_params))
    target = f"{settings.FRONTEND_BASE_URL}/payment-result"
    if params:
        target += "?" + urlencode(params)
    return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)


@router.get("/payments/vnpay/ipn")
def vnpay_ipn(request: Request, uow: UoW):
    """VNPAY IPN callback: pass all query params; verify signature + amount/ref before any PAID state."""
    params = dict(request.query_params)
    return payment_service.process_vnpay_ipn(uow, params, get_gateway())
