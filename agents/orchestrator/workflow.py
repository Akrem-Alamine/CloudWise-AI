import uuid

import structlog
from langgraph.graph import END, StateGraph

from agents.best_practices_auditor.agent import BestPracticesAuditorAgent
from agents.cloud_config_advisor.agent import CloudConfigAdvisorAgent
from agents.critic.agent import CriticAgent
from agents.orchestrator.state import AnalysisState
from agents.planner.agent import PlannerAgent
from agents.report_generator.agent import ReportGeneratorAgent
from agents.security_analyst.agent import SecurityAnalystAgent

logger = structlog.get_logger()

# Agent instances
planner = PlannerAgent()
security_analyst = SecurityAnalystAgent()
best_practices_auditor = BestPracticesAuditorAgent()
cloud_config_advisor = CloudConfigAdvisorAgent()
critic = CriticAgent()
report_generator = ReportGeneratorAgent()


async def plan_node(state: AnalysisState) -> dict:
    """Planner agent decomposes the request."""
    logger.info("workflow.plan", analysis_id=state["analysis_id"])
    result = await planner.run({
        "code_inputs": state["code_inputs"],
        "target_pillars": state["target_pillars"],
        "cloud_providers": state["cloud_providers"],
    })
    return {
        "planner_result": result.content,
        "execution_plan": result.content.get("plan", {}),
        "current_step": "executing",
        "status": "executing",
        "agent_results": {"planner": result.content},
    }


async def security_node(state: AnalysisState) -> dict:
    """Security analyst agent."""
    logger.info("workflow.security", analysis_id=state["analysis_id"])
    result = await security_analyst.run({
        "code_inputs": state["code_inputs"],
        "plan": state.get("execution_plan", {}),
    })
    return {
        "security_result": result.content,
        "agent_results": {"security_analyst": result.content},
    }


async def best_practices_node(state: AnalysisState) -> dict:
    """Best practices auditor agent."""
    logger.info("workflow.best_practices", analysis_id=state["analysis_id"])
    result = await best_practices_auditor.run({
        "code_inputs": state["code_inputs"],
        "target_pillars": state["target_pillars"],
        "plan": state.get("execution_plan", {}),
    })
    return {
        "best_practices_result": result.content,
        "agent_results": {"best_practices_auditor": result.content},
    }


async def cloud_config_node(state: AnalysisState) -> dict:
    """Cloud config advisor agent."""
    logger.info("workflow.cloud_config", analysis_id=state["analysis_id"])
    result = await cloud_config_advisor.run({
        "code_inputs": state["code_inputs"],
        "cloud_providers": state["cloud_providers"],
        "security_result": state.get("security_result", {}),
        "best_practices_result": state.get("best_practices_result", {}),
    })
    return {
        "cloud_config_result": result.content,
        "agent_results": {"cloud_config_advisor": result.content},
    }


async def critic_node(state: AnalysisState) -> dict:
    """Critic agent validates all results."""
    logger.info("workflow.critic", analysis_id=state["analysis_id"])
    result = await critic.run({
        "agent_results": state.get("agent_results", {}),
        "code_inputs": state["code_inputs"],
    })
    return {
        "critic_result": result.content,
        "current_step": "reporting",
        "status": "reporting",
        "agent_results": {"critic": result.content},
    }


async def report_node(state: AnalysisState) -> dict:
    """Report generator agent produces final report."""
    logger.info("workflow.report", analysis_id=state["analysis_id"])
    result = await report_generator.run({
        "agent_results": state.get("agent_results", {}),
        "critic_result": state.get("critic_result", {}),
        "analysis_id": state["analysis_id"],
    })
    return {
        "report_result": result.content,
        "current_step": "complete",
        "status": "complete",
        "agent_results": {"report_generator": result.content},
    }


def should_continue_after_critic(state: AnalysisState) -> str:
    """Decide whether to reroute or proceed to report."""
    critic_result = state.get("critic_result", {})
    if critic_result.get("needs_revision") and state.get("retry_count", 0) < 2:
        return "retry"
    return "report"


# Build the graph
workflow = StateGraph(AnalysisState)

# Add nodes
workflow.add_node("planner", plan_node)
workflow.add_node("security_analyst", security_node)
workflow.add_node("best_practices_auditor", best_practices_node)
workflow.add_node("cloud_config_advisor", cloud_config_node)
workflow.add_node("critic", critic_node)
workflow.add_node("report_generator", report_node)

# Define edges
workflow.set_entry_point("planner")
workflow.add_edge("planner", "security_analyst")
workflow.add_edge("planner", "best_practices_auditor")
workflow.add_edge("security_analyst", "cloud_config_advisor")
workflow.add_edge("best_practices_auditor", "cloud_config_advisor")
workflow.add_edge("cloud_config_advisor", "critic")
workflow.add_conditional_edges(
    "critic",
    should_continue_after_critic,
    {
        "retry": "security_analyst",
        "report": "report_generator",
    },
)
workflow.add_edge("report_generator", END)

# Compile
analysis_graph = workflow.compile()


async def run_analysis_workflow(analysis_id: uuid.UUID) -> dict:
    """Run the full analysis workflow for a given analysis."""
    from backend.app.db.session import async_session_factory
    from backend.app.models.analysis import Analysis
    from backend.app.services.analysis_service import (
        create_analysis_report,
        update_analysis_status,
    )

    async with async_session_factory() as db:
        from sqlalchemy import select
        result = await db.execute(select(Analysis).where(Analysis.id == analysis_id))
        analysis = result.scalar_one_or_none()

        if not analysis:
            logger.error("workflow.analysis_not_found", analysis_id=str(analysis_id))
            return {}

        # Prepare input state
        code_inputs = []
        if analysis.code_content:
            code_inputs.append({
                "code": analysis.code_content,
                "language": analysis.language,
                "filename": "uploaded_code",
            })

        initial_state: AnalysisState = {
            "analysis_id": str(analysis_id),
            "code_inputs": code_inputs,
            "target_pillars": [
                "security", "maintainability", "scalability",
                "observability", "testability", "modularity", "efficiency",
            ],
            "cloud_providers": ["aws", "gcp", "azure"],
            "messages": [],
            "execution_plan": {},
            "planner_result": {},
            "security_result": {},
            "best_practices_result": {},
            "cloud_config_result": {},
            "critic_result": {},
            "report_result": {},
            "agent_results": {},
            "current_step": "planning",
            "retry_count": 0,
            "errors": [],
            "status": "planning",
        }

        try:
            final_state = await analysis_graph.ainvoke(initial_state)

            # Store results
            report_data = final_state.get("report_result", {})
            await update_analysis_status(
                db, analysis, "completed",
                overall_score=report_data.get("overall_score"),
                pillar_scores=report_data.get("pillar_scores"),
                cloud_provider_recommendation=report_data.get("recommended_provider"),
            )
            await create_analysis_report(
                db,
                analysis_id=analysis_id,
                executive_summary=report_data.get("executive_summary"),
                security_findings=final_state.get("security_result"),
                best_practices_findings=final_state.get("best_practices_result"),
                cloud_config_recommendations=final_state.get("cloud_config_result"),
                full_report=report_data,
            )
            await db.commit()
            return final_state

        except Exception as e:
            logger.error("workflow.failed", analysis_id=str(analysis_id), error=str(e))
            await update_analysis_status(db, analysis, "failed")
            await db.commit()
            return {"error": str(e)}
