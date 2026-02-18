import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.schemas.payment import (
    CheckoutSessionResponse,
    SubscriptionResponse,
)
from backend.app.services.payment_service import (
    create_checkout_session,
    get_user_subscription,
    handle_webhook_event,
)

settings = get_settings()
router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/checkout", response_model=CheckoutSessionResponse)
async def create_checkout(
    plan: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if plan not in ("pro", "enterprise"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid plan. Choose 'pro' or 'enterprise'.",
        )
    try:
        result = await create_checkout_session(db, current_user, plan)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return result


@router.get("/subscription", response_model=SubscriptionResponse | None)
async def get_subscription(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    return await get_user_subscription(db, current_user.id)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.stripe_webhook_secret
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook")

    await handle_webhook_event(db, event)
    return {"status": "ok"}
