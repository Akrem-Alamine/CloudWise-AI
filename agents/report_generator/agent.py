import json
from typing import Any

from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm
from agents.report_generator.prompts import REPORT_SYSTEM_PROMPT, REPORT_USER_TEMPLATE


class ReportGeneratorAgent(BaseAgent):
    name = "report_generator"
    description = "Synthesizes all agent outputs into a comprehensive report"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "agent_results": input_data.get("agent_results", {}),
            "critic_result": input_data.get("critic_result", {}),
            "analysis_id": input_data.get("analysis_id", ""),
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        agent_results_str = json.dumps(plan["agent_results"], indent=2, default=str)[:8000]
        critic_str = json.dumps(plan["critic_result"], indent=2, default=str)[:2000]

        user_message = REPORT_USER_TEMPLATE.format(
            analysis_id=plan["analysis_id"],
            agent_results=agent_results_str,
            critic_result=critic_str,
        )

        response, tokens = await invoke_llm(REPORT_SYSTEM_PROMPT, user_message, max_tokens=4096)
        self._tokens_used += tokens

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                result = json.loads(json_str)
            else:
                result = {
                    "executive_summary": "Report generation encountered an error.",
                    "overall_score": 0,
                    "pillar_scores": {},
                }

        return result

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        # Ensure required fields
        if "executive_summary" not in results:
            results["executive_summary"] = "Analysis complete."
        if "overall_score" not in results:
            # Calculate from pillar scores
            pillar_scores = results.get("pillar_scores", {})
            if pillar_scores:
                scores = [v for v in pillar_scores.values() if isinstance(v, int | float)]
                results["overall_score"] = int(sum(scores) / len(scores)) if scores else 0
        results["overall_score"] = max(0, min(100, results.get("overall_score", 0)))
        return results
