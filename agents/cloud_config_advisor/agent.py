import json
from typing import Any

from agents.cloud_config_advisor.prompts import (
    CLOUD_ADVISOR_SYSTEM_PROMPT,
    CLOUD_ADVISOR_USER_TEMPLATE,
)
from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm


class CloudConfigAdvisorAgent(BaseAgent):
    name = "cloud_config_advisor"
    description = "Recommends cloud configurations and compares providers"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "code_inputs": input_data.get("code_inputs", []),
            "cloud_providers": input_data.get("cloud_providers", ["aws", "gcp", "azure"]),
            "security_result": input_data.get("security_result", {}),
            "best_practices_result": input_data.get("best_practices_result", {}),
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        code_summary = "\n".join(
            f"File: {c.get('filename', 'file')}, Language: {c.get('language', 'unknown')}, "
            f"Size: {len(c.get('code', ''))} chars"
            for c in plan["code_inputs"]
        )
        # Include first file snippet for context
        if plan["code_inputs"]:
            code_summary += f"\n\nCode snippet:\n{plan['code_inputs'][0].get('code', '')[:3000]}"

        security_summary = json.dumps(
            {k: v for k, v in plan["security_result"].items()
             if k in ("security_score", "summary", "critical_count", "high_count")},
            default=str,
        )

        practices_summary = json.dumps(
            {k: v for k, v in plan["best_practices_result"].items()
             if k in ("overall_score", "summary", "top_improvements")},
            default=str,
        )

        user_message = CLOUD_ADVISOR_USER_TEMPLATE.format(
            cloud_providers=", ".join(plan["cloud_providers"]),
            code_summary=code_summary[:4000],
            security_summary=security_summary[:1000],
            practices_summary=practices_summary[:1000],
        )

        response, tokens = await invoke_llm(CLOUD_ADVISOR_SYSTEM_PROMPT, user_message)
        self._tokens_used += tokens

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                result = json.loads(json_str)
            else:
                result = {"recommended_provider": "aws", "provider_comparisons": []}

        return result

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        valid_providers = {"aws", "gcp", "azure"}
        if results.get("recommended_provider") not in valid_providers:
            results["recommended_provider"] = "aws"
        return results
