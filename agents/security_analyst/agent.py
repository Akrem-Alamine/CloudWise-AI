import json
from typing import Any

from agents.common.base_agent import BaseAgent
from agents.common.llm import invoke_llm
from agents.security_analyst.prompts import SECURITY_SYSTEM_PROMPT, SECURITY_USER_TEMPLATE
from agents.security_analyst.tools import run_static_checks


class SecurityAnalystAgent(BaseAgent):
    name = "security_analyst"
    description = "Performs comprehensive security analysis including OWASP, secrets, and SAST"

    async def plan(self, input_data: dict[str, Any]) -> dict[str, Any]:
        return {
            "code_inputs": input_data.get("code_inputs", []),
            "static_checks": True,
            "llm_analysis": True,
        }

    async def execute(self, plan: dict[str, Any]) -> dict[str, Any]:
        all_findings = []

        # Run static rule-based checks first
        for code_input in plan["code_inputs"]:
            static_findings = run_static_checks(
                code_input["code"],
                code_input.get("language", "unknown"),
            )
            all_findings.extend(static_findings)

        # LLM-based deep analysis
        code_content = "\n\n".join(
            f"--- {c.get('filename', 'file')} ---\n{c['code']}"
            for c in plan["code_inputs"]
        )

        user_message = SECURITY_USER_TEMPLATE.format(
            code_content=code_content[:8000],
        )

        response, tokens = await invoke_llm(SECURITY_SYSTEM_PROMPT, user_message)
        self._tokens_used += tokens

        try:
            llm_result = json.loads(response)
        except json.JSONDecodeError:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
                llm_result = json.loads(json_str)
            else:
                llm_result = {"findings": [], "security_score": 50}

        # Merge static + LLM findings
        llm_findings = llm_result.get("findings", [])
        all_findings.extend(llm_findings)

        return {
            "security_score": llm_result.get("security_score", 50),
            "findings": all_findings,
            "summary": llm_result.get("summary", ""),
            "critical_count": sum(1 for f in all_findings if f.get("severity") == "critical"),
            "high_count": sum(1 for f in all_findings if f.get("severity") == "high"),
            "medium_count": sum(1 for f in all_findings if f.get("severity") == "medium"),
            "low_count": sum(1 for f in all_findings if f.get("severity") == "low"),
        }

    async def validate(self, results: dict[str, Any]) -> dict[str, Any]:
        # Ensure score is within range
        score = results.get("security_score", 50)
        results["security_score"] = max(0, min(100, score))
        return results
