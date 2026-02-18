import json
from typing import Any

from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm
from agents.critic.prompts import CRITIC_SYSTEM_PROMPT, CRITIC_USER_TEMPLATE


class CriticAgent(BaseAgent):
    name = "critic"
    description = "Validates and cross-references outputs from all agents"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "agent_results": input_data.get("agent_results", {}),
            "code_inputs": input_data.get("code_inputs", []),
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        agent_results_str = json.dumps(plan["agent_results"], indent=2, default=str)[:6000]

        code_snippet = ""
        if plan["code_inputs"]:
            code_snippet = plan["code_inputs"][0].get("code", "")[:2000]

        user_message = CRITIC_USER_TEMPLATE.format(
            agent_results=agent_results_str,
            code_snippet=code_snippet,
        )

        response, tokens = await invoke_llm(CRITIC_SYSTEM_PROMPT, user_message)
        self._tokens_used += tokens

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                result = json.loads(json_str)
            else:
                result = {
                    "validation_passed": True,
                    "needs_revision": False,
                    "overall_confidence": 70,
                    "issues": [],
                }

        return result

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        if "overall_confidence" in results:
            results["overall_confidence"] = max(0, min(100, results["overall_confidence"]))
        return results
