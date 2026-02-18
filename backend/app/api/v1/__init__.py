from fastapi import APIRouter

from backend.app.api.v1.admin import router as admin_router
from backend.app.api.v1.analysis import router as analysis_router
from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.payments import router as payments_router
from backend.app.api.v1.user import router as user_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(analysis_router)
api_router.include_router(payments_router)
api_router.include_router(user_router)
api_router.include_router(admin_router)
