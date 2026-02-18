import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.analysis import AgentExecution, Analysis, AnalysisReport


async def create_analysis(
    db: AsyncSession,
    user_id: uuid.UUID,
    title: str,
    description: str | None = None,
    code_content: str | None = None,
    language: str | None = None,
    repository_url: str | None = None,
) -> Analysis:
    analysis = Analysis(
        user_id=user_id,
        title=title,
        description=description,
        code_content=code_content,
        language=language,
        repository_url=repository_url,
    )
    db.add(analysis)
    await db.flush()
    return analysis


async def get_analysis(db: AsyncSession, analysis_id: uuid.UUID) -> Analysis | None:
    result = await db.execute(select(Analysis).where(Analysis.id == analysis_id))
    return result.scalar_one_or_none()


async def get_user_analyses(
    db: AsyncSession,
    user_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Analysis], int]:
    # Count
    count_result = await db.execute(
        select(func.count()).select_from(Analysis).where(Analysis.user_id == user_id)
    )
    total = count_result.scalar() or 0

    # Paginated results
    offset = (page - 1) * page_size
    result = await db.execute(
        select(Analysis)
        .where(Analysis.user_id == user_id)
        .order_by(Analysis.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    analyses = list(result.scalars().all())
    return analyses, total


async def update_analysis_status(
    db: AsyncSession,
    analysis: Analysis,
    status: str,
    **kwargs,
) -> Analysis:
    analysis.status = status
    if status == "completed":
        analysis.completed_at = datetime.now(UTC)
    for key, value in kwargs.items():
        if hasattr(analysis, key):
            setattr(analysis, key, value)
    await db.flush()
    return analysis


async def create_analysis_report(
    db: AsyncSession,
    analysis_id: uuid.UUID,
    **report_data,
) -> AnalysisReport:
    report = AnalysisReport(analysis_id=analysis_id, **report_data)
    db.add(report)
    await db.flush()
    return report


async def get_analysis_report(
    db: AsyncSession, analysis_id: uuid.UUID
) -> AnalysisReport | None:
    result = await db.execute(
        select(AnalysisReport).where(AnalysisReport.analysis_id == analysis_id)
    )
    return result.scalar_one_or_none()


async def create_agent_execution(
    db: AsyncSession,
    analysis_id: uuid.UUID,
    agent_name: str,
) -> AgentExecution:
    execution = AgentExecution(
        analysis_id=analysis_id,
        agent_name=agent_name,
        status="pending",
    )
    db.add(execution)
    await db.flush()
    return execution


async def update_agent_execution(
    db: AsyncSession,
    execution: AgentExecution,
    **kwargs,
) -> AgentExecution:
    for key, value in kwargs.items():
        if hasattr(execution, key):
            setattr(execution, key, value)
    await db.flush()
    return execution
