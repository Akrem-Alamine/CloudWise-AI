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

# ── Zero-Trust Level 3 ────────────────────────────────────────────────────────
from zero_trust.exceptions import AgentQuarantinedError, PolicyBlockedError
from zero_trust.policy_engine import PolicyDecision, get_policy_engine
from zero_trust.rag_integrity import RAGIntegrityGuard

logger = structlog.get_logger()

# Agent instances
planner = PlannerAgent()
security_analyst = SecurityAnalystAgent()
best_practices_auditor = BestPracticesAuditorAgent()
cloud_config_advisor = CloudConfigAdvisorAgent()
critic = CriticAgent()
report_generator = ReportGeneratorAgent()


def _zt_check(agent_id: str, action: str, context: dict) -> dict:
    """Run a Zero-Trust policy check and return modified context if needed.

    Raises PolicyBlockedError / AgentQuarantinedError on denial.
    Returns the (possibly modified) context dict.
    """
    engine = get_policy_engine()
    try:
        result = engine.evaluate_request(agent_id, action, context)
    except AgentQuarantinedError:
        raise
    if result.decision == PolicyDecision.BLOCK:
        raise PolicyBlockedError(f"[ZT] {agent_id}.{action} blocked: {result.reason}")
    if result.decision == PolicyDecision.MODIFY and result.modified_permissions:
        context = {**context, **result.modified_permissions}
    return context


async def plan_node(state: AnalysisState) -> dict:
    """Planner agent decomposes the request."""
    logger.info("workflow.plan", analysis_id=state["analysis_id"])
    ctx = _zt_check("planner", "decompose_request", {
        "contract_hash": _hash_inputs(state["code_inputs"]),
    })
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
    _zt_check("security_analyst", "run_static_scan", {
        "tool": "detect_sast",
        "contract_hash": _hash_inputs(state["code_inputs"]),
    })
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
    _zt_check("best_practices_auditor", "run_lint", {
        "tool": "pillar_analysis",
        "contract_hash": _hash_inputs(state["code_inputs"]),
    })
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
    _zt_check("cloud_config_advisor", "estimate_cost", {"tool": "provider_comparison"})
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
    """Critic agent validates all results.

    Also performs Zero-Trust coherence check between security and
    best-practices scores, triggering Deep Audit if the delta is too large.
    """
    logger.info("workflow.critic", analysis_id=state["analysis_id"])

    # ── ZT Level 3: inter-agent coherence check ────────────────────────────
    sec_score = state.get("security_result", {}).get("overall_score")
    bp_score  = state.get("best_practices_result", {}).get("overall_score")
    engine = get_policy_engine()
    coherence_warning = engine.check_inter_agent_coherence(
        sec_score, bp_score, analysis_id=state["analysis_id"]
    )
    if coherence_warning:
        logger.warning("workflow.zt_coherence_alert", msg=coherence_warning)
        engine.risk_monitor.record_suspicious("critic", 0.1)

    _zt_check("critic", "flag_inconsistency", {
        "static_risk_score": sec_score,
        "dynamic_risk_score": bp_score,
    })

    result = await critic.run({
        "agent_results": state.get("agent_results", {}),
        "code_inputs": state["code_inputs"],
    })

    critic_content = result.content
    if coherence_warning:
        critic_content["zt_coherence_warning"] = coherence_warning

    return {
        "critic_result": critic_content,
        "current_step": "reporting",
        "status": "reporting",
        "agent_results": {"critic": critic_content},
    }


async def report_node(state: AnalysisState) -> dict:
    """Report generator agent produces final report."""
    logger.info("workflow.report", analysis_id=state["analysis_id"])
    _zt_check("report_generator", "write_report", {"tool": "synthesise_report"})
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
    """Decide whether to retry or proceed to report."""
    critic_result = state.get("critic_result", {})
    if critic_result.get("needs_revision") and state.get("retry_count", 0) < 2:
        return "retry"
    return "report"


# ── Build the graph ───────────────────────────────────────────────────────────
workflow = StateGraph(AnalysisState)

workflow.add_node("planner",               plan_node)
workflow.add_node("security_analyst",      security_node)
workflow.add_node("best_practices_auditor", best_practices_node)
workflow.add_node("cloud_config_advisor",  cloud_config_node)
workflow.add_node("critic",                critic_node)
workflow.add_node("report_generator",      report_node)

workflow.set_entry_point("planner")
workflow.add_edge("planner", "security_analyst")
workflow.add_edge("planner", "best_practices_auditor")
workflow.add_edge("security_analyst", "cloud_config_advisor")
workflow.add_edge("best_practices_auditor", "cloud_config_advisor")
workflow.add_edge("cloud_config_advisor", "critic")
workflow.add_conditional_edges(
    "critic",
    should_continue_after_critic,
    {"retry": "security_analyst", "report": "report_generator"},
)
workflow.add_edge("report_generator", END)

analysis_graph = workflow.compile()


# ── Main entry point ──────────────────────────────────────────────────────────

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

        except (PolicyBlockedError, AgentQuarantinedError) as e:
            logger.error("workflow.zt_blocked", analysis_id=str(analysis_id), error=str(e))
            await update_analysis_status(db, analysis, "failed")
            await db.commit()
            return {"error": str(e), "zt_blocked": True}

        except Exception as e:
            logger.error("workflow.failed", analysis_id=str(analysis_id), error=str(e))
            await update_analysis_status(db, analysis, "failed")
            await db.commit()
            return {"error": str(e)}


# ── Helper ────────────────────────────────────────────────────────────────────

def _hash_inputs(code_inputs: list[dict]) -> str:
    """Stable SHA-256 of the combined code inputs for ZT contract-frequency tracking."""
    import hashlib
    import json
    raw = json.dumps(
        [{"code": c.get("code", "")[:256]} for c in code_inputs],
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()
