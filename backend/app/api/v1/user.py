from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.schemas.user import UserResponse, UserUpdate
from backend.app.services.user_service import update_user

router = APIRouter(prefix="/user", tags=["user"])


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(current_user: CurrentUser):
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_current_user(
    data: UserUpdate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    updated = await update_user(
        db,
        current_user,
        full_name=data.full_name,
        email=data.email,
    )
    return updated
