import uuid
from datetime import UTC, datetime, timedelta

import jwt

import backend.app.config as config_module


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    requires_2fa: bool = False,
) -> str:
    settings = config_module.get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "requires_2fa": requires_2fa,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.jwt_private_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: uuid.UUID) -> str:
    settings = config_module.get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=settings.refresh_token_expire_days),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.jwt_private_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    settings = config_module.get_settings()
    return jwt.decode(
        token,
        settings.jwt_public_key,
        algorithms=[settings.jwt_algorithm],
    )


def create_token_pair(
    user_id: uuid.UUID, role: str, requires_2fa: bool = False
) -> dict[str, str]:
    return {
        "access_token": create_access_token(user_id, role, requires_2fa),
        "refresh_token": create_refresh_token(user_id),
        "token_type": "bearer",
        "requires_2fa": requires_2fa,
    }
