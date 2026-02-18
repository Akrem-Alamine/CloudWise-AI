from typing import Annotated, Any

from langgraph.graph import add_messages
from typing_extensions import TypedDict


def merge_dicts(left: dict, right: dict) -> dict:
    """Merge two dicts, with right overriding left."""
    merged = {**left}
    for key, value in right.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = merge_dicts(merged[key], value)
        else:
            merged[key] = value
    return merged


class AnalysisState(TypedDict):
    """State for the analysis workflow."""
    # Input
    analysis_id: str
    code_inputs: list[dict[str, Any]]
    target_pillars: list[str]
    cloud_providers: list[str]

    # Messages for LangGraph
    messages: Annotated[list, add_messages]

    # Execution plan
    execution_plan: dict[str, Any]

    # Agent results
    planner_result: dict[str, Any]
    security_result: dict[str, Any]
    best_practices_result: dict[str, Any]
    cloud_config_result: dict[str, Any]
    critic_result: dict[str, Any]
    report_result: dict[str, Any]

    # Aggregated
    agent_results: Annotated[dict[str, Any], merge_dicts]

    # Control flow
    current_step: str
    retry_count: int
    errors: list[str]
    status: str  # planning, executing, reviewing, reporting, complete, failed
