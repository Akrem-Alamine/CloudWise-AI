import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.middleware.auth import CurrentUser
from backend.app.schemas.analysis import (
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
from backend.app.services.repo_service import clone_and_read_repo, detect_language, extract_zip

# ── Zero-Trust Level 1 ────────────────────────────────────────────────────────
from zero_trust.exceptions import RateLimitError, ValidationError
from zero_trust.input_validator import validate_code_text, validate_upload

router = APIRouter(prefix="/analysis", tags=["analysis"])

MAX_ZIP_SIZE = 50 * 1024 * 1024  # 50MB


async def _run_analysis_workflow(analysis_id: uuid.UUID) -> None:
    """Background task to run the agent workflow."""
    from agents.orchestrator.workflow import run_analysis_workflow

    try:
        await run_analysis_workflow(analysis_id)
    except Exception as e:
        import structlog
        logger = structlog.get_logger()
        logger.error("background_workflow.failed", analysis_id=str(analysis_id), error=str(e))
        from backend.app.db.session import async_session_factory
        from backend.app.services.analysis_service import get_analysis, update_analysis_status
        try:
            async with async_session_factory() as db:
                analysis = await get_analysis(db, analysis_id)
                if analysis and analysis.status != "completed":
                    await update_analysis_status(db, analysis, "failed")
                    await db.commit()
        except Exception:
            pass


@router.post("/upload", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
async def upload_analysis(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    title: str = Form("Untitled Analysis"),
    description: str = Form(""),
    repository_url: str = Form(""),
    language: str = Form(""),
    file: UploadFile | None = File(None),
):
    ip_address = request.client.host if request.client else "unknown"
    user_id_str = str(current_user.id)
    code_content: str | None = None
    detected_language: str | None = language or None

    if file and file.filename:
        # ZIP file upload
        if not file.filename.lower().endswith(".zip"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only ZIP files are supported",
            )
        zip_bytes = await file.read()
        if len(zip_bytes) > MAX_ZIP_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File too large (max 50MB)",
            )

        # ── ZT Level 1: validate raw bytes before extraction ──────────────
        try:
            zt_result = await validate_upload(
                file_bytes=zip_bytes,
                filename=file.filename,
                user_id=user_id_str,
                ip_address=ip_address,
            )
        except RateLimitError as exc:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))

        if not zt_result.is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=zt_result.rejection_reason or "File validation failed",
            )

        try:
            code_content = extract_zip(zip_bytes)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

        if not code_content.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No code files found in ZIP archive",
            )

        # ── ZT Level 1: scan extracted code for dangerous patterns ─────────
        code_zt = validate_code_text(code_content, user_id_str, ip_address)
        if code_zt.detected_patterns:
            # Store risk metadata in description for audit trail
            risk_note = f" [ZT flags: {', '.join(code_zt.detected_patterns[:5])}]"
            description = (description or "") + risk_note

        if not detected_language:
            detected_language = detect_language(code_content)

    elif repository_url:
        if not repository_url.startswith(("https://github.com/", "https://gitlab.com/", "git@")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please provide a valid GitHub or GitLab repository URL",
            )
        try:
            code_content = await clone_and_read_repo(repository_url)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

        if not code_content.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No code files found in repository",
            )

        # ── ZT Level 1: scan cloned repo code ─────────────────────────────
        try:
            code_zt = validate_code_text(code_content, user_id_str, ip_address)
        except RateLimitError as exc:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))

        if code_zt.detected_patterns:
            risk_note = f" [ZT flags: {', '.join(code_zt.detected_patterns[:5])}]"
            description = (description or "") + risk_note

        if not detected_language:
            detected_language = detect_language(code_content)

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a ZIP file or provide a repository URL",
        )

    analysis = await create_analysis(
        db,
        user_id=current_user.id,
        title=title,
        description=description or None,
        code_content=code_content,
        language=detected_language,
        repository_url=repository_url or None,
    )

    await update_analysis_status(db, analysis, "processing")
    await db.commit()
    background_tasks.add_task(_run_analysis_workflow, analysis.id)

    return analysis


@router.get("", response_model=AnalysisListResponse)
async def list_analyses(
    current_user: CurrentUser,
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
):
    analyses, total = await get_user_analyses(db, current_user.id, page, page_size)
    return AnalysisListResponse(items=analyses, total=total, page=page, page_size=page_size)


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
