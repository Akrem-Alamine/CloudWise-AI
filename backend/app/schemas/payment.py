import uuid
from datetime import datetime

from pydantic import BaseModel


class PaymentResponse(BaseModel):
    id: uuid.UUID
    amount: float
    currency: str
    status: str
    description: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SubscriptionCreate(BaseModel):
    plan: str  # pro, enterprise
    payment_method_id: str


class SubscriptionResponse(BaseModel):
    id: uuid.UUID
    plan: str
    status: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    canceled_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SubscriptionCancel(BaseModel):
    reason: str | None = None


class CheckoutSessionResponse(BaseModel):
    session_id: str
    url: str


class WebhookEvent(BaseModel):
    type: str
    data: dict
