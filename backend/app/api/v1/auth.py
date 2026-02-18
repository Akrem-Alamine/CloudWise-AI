import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.schemas.user import (
    PasswordChangeRequest,
    TOTPSetupResponse,
    TOTPVerifyRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from backend.app.security.jwt import create_token_pair, decode_token
from backend.app.security.password import hash_password, verify_password
from backend.app.security.totp import (
    generate_qr_code_base64,
    generate_totp_secret,
    get_totp_uri,
    verify_totp,
)
from backend.app.services.audit_service import log_action
from backend.app.services.user_service import authenticate_user, create_user, get_user_by_id

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: UserCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await create_user(db, data.email, data.password, data.full_name)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    await log_action(db, "user.register", user.id, "user", str(user.id), request=request)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    data: UserLogin,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    try:
        user = await authenticate_user(db, data.email, data.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail=str(e))

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    requires_2fa = user.totp_enabled
    tokens = create_token_pair(user.id, user.role, requires_2fa=requires_2fa)
    await log_action(db, "user.login", user.id, "user", str(user.id), request=request)

    return TokenResponse(**tokens, requires_2fa=requires_2fa)


@router.post("/verify-2fa", response_model=TokenResponse)
async def verify_2fa(
    data: TOTPVerifyRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if not current_user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA not set up",
        )

    if not verify_totp(current_user.totp_secret, data.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid 2FA code",
        )

    # Issue new tokens without 2FA requirement
    tokens = create_token_pair(current_user.id, current_user.role, requires_2fa=False)
    return TokenResponse(**tokens, requires_2fa=False)


@router.post("/setup-2fa", response_model=TOTPSetupResponse)
async def setup_2fa(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    secret = generate_totp_secret()
    uri = get_totp_uri(secret, current_user.email)
    qr_code = generate_qr_code_base64(uri)

    # Store the secret (will be confirmed on first verification)
    current_user.totp_secret = secret
    await db.flush()

    return TOTPSetupResponse(secret=secret, provisioning_uri=uri, qr_code_base64=qr_code)


@router.post("/confirm-2fa", response_model=dict)
async def confirm_2fa(
    data: TOTPVerifyRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if not current_user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Set up 2FA first",
        )

    if not verify_totp(current_user.totp_secret, data.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid 2FA code",
        )

    current_user.totp_enabled = True
    await db.flush()
    return {"message": "2FA enabled successfully"}


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    data: TokenRefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        payload = decode_token(data.refresh_token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )

    user_id = uuid.UUID(payload["sub"])
    user = await get_user_by_id(db, user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    tokens = create_token_pair(user.id, user.role)
    return TokenResponse(**tokens)


@router.post("/change-password")
async def change_password(
    data: PasswordChangeRequest,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(data.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    current_user.hashed_password = hash_password(data.new_password)
    await db.flush()
    return {"message": "Password changed successfully"}
