"""Public feature configuration for clients."""
from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings
from app.integrations.llm import chatbot_configured

router = APIRouter()


class FeaturesOut(BaseModel):
    counter_sale: bool
    pay_at_store: bool
    chatbot: bool
    pickup_hold_hours: int


@router.get("/config/features", response_model=FeaturesOut)
def get_features() -> FeaturesOut:
    settings = get_settings()
    return FeaturesOut(
        counter_sale=settings.FEATURE_COUNTER_SALE,
        pay_at_store=settings.FEATURE_PAY_AT_STORE,
        chatbot=chatbot_configured(),
        pickup_hold_hours=settings.PICKUP_HOLD_HOURS,
    )
