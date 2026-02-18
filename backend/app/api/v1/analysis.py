import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.schemas.analysis import (
    AnalysisCreate,
    AnalysisListResponse,
    AnalysisReportResponse,
    AnalysisResponse,
)
from backend.app.services.analysis_service import (
    create_analysis,
    get_analysis,
    get_analysis_report,
    get_user_analyses,
    update_analysis_status,
)

router = APIRouter(prefix="/analysis", tags=["analysis"])


async def _run_analysis_workflow(analysis_id: uuid.UUID) -> None:
    """Background task to run the agent workflow."""
    from agents.orchestrator.workflow import run_analysis_workflow

    try:
        await run_analysis_workflow(analysis_id)
    except Exception:
        # Error handling is done within the workflow
        pass


@router.post("/upload", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
async def upload_analysis(
    data: AnalysisCreate,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    if not data.code_content and not data.repository_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either code_content or repository_url must be provided",
        )

    analysis = await create_analysis(
        db,
        user_id=current_user.id,
        title=data.title,
        description=data.description,
        code_content=data.code_content,
        language=data.language,
        repository_url=data.repository_url,
    )

    await update_analysis_status(db, analysis, "processing")
    background_tasks.add_task(_run_analysis_workflow, analysis.id)

    return analysis


@router.get("/", response_model=AnalysisListResponse)
async def list_analyses(
    current_user: CurrentUser,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    analyses, total = await get_user_analyses(db, current_user.id, page, page_size)
    return AnalysisListResponse(
        items=analyses,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis_detail(
    analysis_id: uuid.UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    analysis = await get_analysis(db, analysis_id)
    if not analysis or analysis.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    return analysis


@router.get("/{analysis_id}/report", response_model=AnalysisReportResponse)
async def get_report(
    analysis_id: uuid.UUID,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    analysis = await get_analysis(db, analysis_id)
    if not analysis or analysis.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")

    report = await get_analysis_report(db, analysis_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not ready")
    return report
