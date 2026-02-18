from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.models.analysis import Analysis
from backend.app.models.audit_log import AuditLog
from backend.app.models.user import User
from backend.app.security.rbac import Role, require_role

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats")
@require_role(Role.ADMIN)
async def get_system_stats(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    user_count = await db.execute(select(func.count()).select_from(User))
    analysis_count = await db.execute(select(func.count()).select_from(Analysis))

    return {
        "total_users": user_count.scalar() or 0,
        "total_analyses": analysis_count.scalar() or 0,
    }


@router.get("/audit-logs")
@require_role(Role.ADMIN)
async def get_audit_logs(
    current_user: CurrentUser,
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    result = await db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    logs = result.scalars().all()
    return {"items": [{"id": str(l.id), "action": l.action, "created_at": str(l.created_at)} for l in logs]}
