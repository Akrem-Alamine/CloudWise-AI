import uuid

import stripe
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import get_settings
from backend.app.models.payment import Payment, Subscription
from backend.app.models.user import User

settings = get_settings()
stripe.api_key = settings.stripe_secret_key


async def create_checkout_session(
    db: AsyncSession,
    user: User,
    plan: str,
) -> dict:
    price_id = {
        "pro": settings.stripe_price_pro_monthly,
        "enterprise": settings.stripe_price_enterprise_monthly,
    }.get(plan)

    if not price_id:
        raise ValueError(f"Invalid plan: {plan}")

    # Ensure user has a Stripe customer
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name,
            metadata={"user_id": str(user.id)},
        )
        user.stripe_customer_id = customer.id
        await db.flush()

    session = stripe.checkout.Session.create(
        customer=user.stripe_customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url="http://localhost:3000/subscription/success?session_id={CHECKOUT_SESSION_ID}",
        cancel_url="http://localhost:3000/subscription/cancel",
        metadata={"user_id": str(user.id), "plan": plan},
    )

    return {"session_id": session.id, "url": session.url}


async def handle_webhook_event(db: AsyncSession, event: dict) -> None:
    event_type = event["type"]
    data = event["data"]["object"]

    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(db, data)
    elif event_type == "invoice.payment_succeeded":
        await _handle_payment_succeeded(db, data)
    elif event_type == "customer.subscription.updated":
        await _handle_subscription_updated(db, data)
    elif event_type == "customer.subscription.deleted":
        await _handle_subscription_deleted(db, data)


async def _handle_checkout_completed(db: AsyncSession, data: dict) -> None:
    user_id = uuid.UUID(data["metadata"]["user_id"])
    plan = data["metadata"]["plan"]
    subscription_id = data.get("subscription")

    if subscription_id:
        subscription = Subscription(
            user_id=user_id,
            stripe_subscription_id=subscription_id,
            plan=plan,
            status="active",
        )
        db.add(subscription)
        await db.flush()


async def _handle_payment_succeeded(db: AsyncSession, data: dict) -> None:
    customer_id = data.get("customer")
    result = await db.execute(
        select(User).where(User.stripe_customer_id == customer_id)
    )
    user = result.scalar_one_or_none()
    if user:
        payment = Payment(
            user_id=user.id,
            stripe_payment_intent_id=data.get("payment_intent", data.get("id")),
            amount=data.get("amount_paid", 0) / 100,
            currency=data.get("currency", "usd"),
            status="succeeded",
        )
        db.add(payment)
        await db.flush()


async def _handle_subscription_updated(db: AsyncSession, data: dict) -> None:
    result = await db.execute(
        select(Subscription).where(
            Subscription.stripe_subscription_id == data["id"]
        )
    )
    sub = result.scalar_one_or_none()
    if sub:
        sub.status = data.get("status", sub.status)
        await db.flush()


async def _handle_subscription_deleted(db: AsyncSession, data: dict) -> None:
    result = await db.execute(
        select(Subscription).where(
            Subscription.stripe_subscription_id == data["id"]
        )
    )
    sub = result.scalar_one_or_none()
    if sub:
        sub.status = "canceled"
        await db.flush()


async def get_user_subscription(db: AsyncSession, user_id: uuid.UUID) -> Subscription | None:
    result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status == "active")
        .order_by(Subscription.created_at.desc())
    )
    return result.scalar_one_or_none()
