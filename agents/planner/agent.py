import json
from typing import Any

from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm
from agents.planner.prompts import PLANNER_SYSTEM_PROMPT, PLANNER_USER_TEMPLATE


class PlannerAgent(BaseAgent):
    name = "planner"
    description = "Decomposes analysis requests into structured execution plans"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "code_inputs": input_data.get("code_inputs", []),
            "target_pillars": input_data.get("target_pillars", []),
            "cloud_providers": input_data.get("cloud_providers", []),
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        code_content = "\n\n".join(
            f"--- {c.get('filename', 'file')} ({c.get('language', 'unknown')}) ---\n{c['code']}"
            for c in plan["code_inputs"]
        )

        user_message = PLANNER_USER_TEMPLATE.format(
            target_pillars=", ".join(plan["target_pillars"]),
            cloud_providers=", ".join(plan["cloud_providers"]),
            code_content=code_content[:8000],  # Limit for context window
        )

        response, tokens = await invoke_llm(PLANNER_SYSTEM_PROMPT, user_message)
        self._tokens_used += tokens

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                result = json.loads(json_str)
            else:
                result = {"plan": {"raw_response": response}}

        return result

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        if "plan" not in results:
            results = {"plan": results}
        return results
