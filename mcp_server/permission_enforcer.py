"""Least-privilege permission enforcement for MCP tools."""

import structlog

logger = structlog.get_logger()

# Default permission matrix: agent -> allowed tools
DEFAULT_PERMISSIONS: dict[str, set[str]] = {
    "planner": {"detect_language", "detect_frameworks", "analyze_structure"},
    "security_analyst": {
        "detect_language", "scan_secrets", "scan_owasp",
        "scan_dependencies", "run_sast",
    },
    "best_practices_auditor": {
        "detect_language", "calculate_complexity", "check_naming",
        "count_lines", "analyze_patterns",
    },
    "cloud_config_advisor": {
        "get_provider_services", "estimate_cost", "compare_providers",
        "generate_deployment_config",
    },
    "critic": {
        "verify_findings", "check_consistency", "validate_scores",
    },
    "report_generator": {
        "calculate_weighted_score", "prioritize_actions", "format_report",
    },
}


class PermissionEnforcer:
    def __init__(self, permissions: dict[str, set[str]] | None = None):
        self._permissions = permissions or DEFAULT_PERMISSIONS

    def check_permission(self, agent: str, tool: str) -> bool:
        """Check if an agent has permission to use a tool."""
        allowed_tools = self._permissions.get(agent)
        if allowed_tools is None:
            logger.warning("permission.unknown_agent", agent=agent, tool=tool)
            return False
        return tool in allowed_tools

    def grant_permission(self, agent: str, tool: str) -> None:
        """Grant a permission to an agent."""
        if agent not in self._permissions:
            self._permissions[agent] = set()
        self._permissions[agent].add(tool)
        logger.info("permission.granted", agent=agent, tool=tool)

    def revoke_permission(self, agent: str, tool: str) -> None:
        """Revoke a permission from an agent."""
        if agent in self._permissions:
            self._permissions[agent].discard(tool)
            logger.info("permission.revoked", agent=agent, tool=tool)

    def get_agent_permissions(self, agent: str) -> set[str]:
        """Get all tools an agent can access."""
        return self._permissions.get(agent, set())
