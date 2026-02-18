import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class AnalysisCreate(BaseModel):
    title: str = Field(max_length=500)
    description: str | None = None
    code_content: str | None = None
    language: str | None = None
    repository_url: str | None = None


class AnalysisResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str | None
    status: str
    language: str | None
    overall_score: int | None
    pillar_scores: dict | None
    cloud_provider_recommendation: str | None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class AnalysisListResponse(BaseModel):
    items: list[AnalysisResponse]
    total: int
    page: int
    page_size: int


class AnalysisReportResponse(BaseModel):
    id: uuid.UUID
    analysis_id: uuid.UUID
    executive_summary: str | None
    security_findings: dict | None
    best_practices_findings: dict | None
    cloud_config_recommendations: dict | None
    deployment_guide: dict | None
    full_report: dict | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentExecutionResponse(BaseModel):
    id: uuid.UUID
    analysis_id: uuid.UUID
    agent_name: str
    status: str
    tokens_used: int | None
    duration_ms: int | None
    started_at: datetime | None
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class PillarScore(BaseModel):
    name: str
    score: int = Field(ge=0, le=100)
    findings: list[str]
    recommendations: list[str]


class CloudProviderComparison(BaseModel):
    provider: str
    score: int
    estimated_monthly_cost: float
    pros: list[str]
    cons: list[str]
    services: list[str]
