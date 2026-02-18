from typing import Any

from pydantic import BaseModel, Field


class CodeInput(BaseModel):
    code: str
    language: str | None = None
    filename: str | None = None
    repository_url: str | None = None


class AnalysisRequest(BaseModel):
    analysis_id: str
    code_inputs: list[CodeInput]
    target_pillars: list[str] = Field(
        default=["security", "maintainability", "scalability", "observability",
                 "testability", "modularity", "efficiency"]
    )
    cloud_providers: list[str] = Field(default=["aws", "gcp", "azure"])
    depth: str = "standard"  # quick, standard, deep


class PillarFinding(BaseModel):
    pillar: str
    score: int = Field(ge=0, le=100)
    severity: str  # info, low, medium, high, critical
    title: str
    description: str
    recommendation: str
    code_reference: str | None = None
    line_number: int | None = None


class SecurityFinding(BaseModel):
    category: str  # owasp_top_10, secrets, dependencies, sast
    severity: str
    title: str
    description: str
    cwe_id: str | None = None
    owasp_category: str | None = None
    affected_code: str | None = None
    remediation: str


class CloudRecommendation(BaseModel):
    provider: str
    overall_score: int
    estimated_monthly_cost: float
    services: list[dict[str, Any]]
    pros: list[str]
    cons: list[str]
    deployment_config: dict[str, Any] = Field(default_factory=dict)


class ExecutionPlan(BaseModel):
    steps: list[dict[str, Any]]
    estimated_agents: list[str]
    priority_order: list[str]


class AgentResult(BaseModel):
    agent_name: str
    status: str  # success, partial, failed
    findings: list[dict[str, Any]] = Field(default_factory=list)
    score: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
