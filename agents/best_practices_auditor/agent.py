import json
from typing import Any

from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm
from agents.best_practices_auditor.prompts import AUDITOR_SYSTEM_PROMPT, AUDITOR_USER_TEMPLATE


class BestPracticesAuditorAgent(BaseAgent):
    name = "best_practices_auditor"
    description = "Analyzes code across 7 quality pillars"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "code_inputs": input_data.get("code_inputs", []),
            "target_pillars": input_data.get("target_pillars", []),
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        code_content = "\n\n".join(
            f"--- {c.get('filename', 'file')} ---\n{c['code']}"
            for c in plan["code_inputs"]
        )

        user_message = AUDITOR_USER_TEMPLATE.format(
            target_pillars=", ".join(plan["target_pillars"]),
            code_content=code_content[:8000],
        )

        response, tokens = await invoke_llm(AUDITOR_SYSTEM_PROMPT, user_message)
        self._tokens_used += tokens

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                result = json.loads(json_str)
            else:
                result = {"overall_score": 50, "pillar_scores": {}}

        return result

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        # Ensure all scores are in range
        if "pillar_scores" in results:
            for pillar, data in results["pillar_scores"].items():
                if isinstance(data, dict) and "score" in data:
                    data["score"] = max(0, min(100, data["score"]))

        if "overall_score" in results:
            results["overall_score"] = max(0, min(100, results["overall_score"]))

        return results
