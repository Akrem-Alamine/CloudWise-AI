"""Zero-Trust Level 3 — Central Policy Engine.

The ZeroTrustPolicyEngine is the single authorisation gate for all
agent actions.  It:
  - Maintains a per-agent permission matrix (what each agent may do)
  - Evaluates every request against dynamic risk thresholds
  - Raises the circuit breaker after N suspicious responses
  - Quarantines misbehaving agents automatically
  - Logs every decision with full context

Decision lifecycle
------------------
  evaluate_request(agent_id, action, context)
    → ALLOW  — proceed normally
    → MODIFY — proceed with reduced permissions (returned in modified_permissions)
    → BLOCK  — raise PolicyBlockedError

Usage:
    engine = ZeroTrustPolicyEngine()
    decision = engine.evaluate_request("security_analyst", "run_static_scan", ctx)
    if decision.decision == PolicyDecision.BLOCK:
        raise PolicyBlockedError(decision.reason)
"""

import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Optional

from zero_trust.audit_logger import audit_log
from zero_trust.config import get_zt_config
from zero_trust.exceptions import AgentQuarantinedError, PolicyBlockedError

# ── Constants ─────────────────────────────────────────────────────────────────

KNOWN_AGENTS = {
    "planner",
    "security_analyst",
    "best_practices_auditor",
    "cloud_config_advisor",
    "critic",
    "report_generator",
}

# Default permission matrix: agent → set of allowed actions
DEFAULT_AGENT_PERMISSIONS: dict[str, set[str]] = {
    "planner":                 {"decompose_request", "read_code", "call_llm"},
    "security_analyst":        {"read_code", "run_static_scan", "call_llm", "access_rag"},
    "best_practices_auditor":  {"read_code", "run_lint", "call_llm", "access_rag"},
    "cloud_config_advisor":    {"read_results", "call_llm", "access_rag", "estimate_cost"},
    "critic":                  {"read_results", "call_llm", "flag_inconsistency"},
    "report_generator":        {"read_results", "call_llm", "write_report"},
}

# Tool access matrix: agent → set of tools it may invoke
DEFAULT_TOOL_MATRIX: dict[str, set[str]] = {
    "planner":                 {"detect_language", "detect_frameworks"},
    "security_analyst":        {"detect_secrets", "detect_owasp", "detect_sast"},
    "best_practices_auditor":  {"complexity_check", "naming_check", "pillar_analysis"},
    "cloud_config_advisor":    {"provider_comparison", "cost_estimation"},
    "critic":                  {"validate_scores", "cross_reference"},
    "report_generator":        {"synthesise_report"},
}


# ── PolicyDecision enum ───────────────────────────────────────────────────────

class PolicyDecision(StrEnum):
    ALLOW    = "allow"
    MODIFY   = "modify"
    BLOCK    = "block"


@dataclass
class PolicyResult:
    """Result of a single policy evaluation."""
    decision: PolicyDecision
    reason: str
    modified_permissions: Optional[dict[str, Any]] = None


# ── Agent Risk Monitor ────────────────────────────────────────────────────────

class AgentRiskMonitor:
    """Track per-agent anomaly score and suspicious-response count.

    anomaly_score: float in [0, 1].  0 = fully trusted, 1 = quarantined.
    It increases on suspicious events and decays over time (half-life 10 min).
    """

    DECAY_HALF_LIFE = 600.0   # seconds

    def __init__(self) -> None:
        self._scores: dict[str, float] = defaultdict(float)
        self._suspicious_counts: dict[str, int] = defaultdict(int)
        self._suspicious_timestamps: dict[str, list[float]] = defaultdict(list)
        self._quarantined: set[str] = set()
        self._last_updated: dict[str, float] = {}
        self._lock = threading.Lock()

    def record_suspicious(self, agent_id: str, weight: float = 0.2) -> None:
        """Increment an agent's anomaly score by weight (capped at 1.0).

        Args:
            agent_id: The misbehaving agent.
            weight: How much to increase the anomaly score (default 0.2).
        """
        with self._lock:
            self._decay(agent_id)
            self._scores[agent_id] = min(1.0, self._scores[agent_id] + weight)
            self._suspicious_counts[agent_id] += 1
            self._suspicious_timestamps[agent_id].append(time.time())

    def record_normal(self, agent_id: str) -> None:
        """Slightly decrease anomaly score on normal behaviour."""
        with self._lock:
            self._decay(agent_id)
            self._scores[agent_id] = max(0.0, self._scores[agent_id] - 0.05)

    def get_score(self, agent_id: str) -> float:
        """Return current anomaly score for agent (with decay applied)."""
        with self._lock:
            self._decay(agent_id)
            return self._scores[agent_id]

    def quarantine(self, agent_id: str) -> None:
        """Permanently quarantine an agent until manually cleared."""
        with self._lock:
            self._quarantined.add(agent_id)
            self._scores[agent_id] = 1.0

    def is_quarantined(self, agent_id: str) -> bool:
        with self._lock:
            return agent_id in self._quarantined

    def clear_quarantine(self, agent_id: str) -> None:
        """Remove agent from quarantine (manual admin action)."""
        with self._lock:
            self._quarantined.discard(agent_id)
            self._scores[agent_id] = 0.3  # Start with slightly elevated score

    def recent_suspicious_count(self, agent_id: str, window_seconds: float) -> int:
        """Count suspicious events within the last window_seconds."""
        cutoff = time.time() - window_seconds
        with self._lock:
            return sum(1 for ts in self._suspicious_timestamps[agent_id] if ts > cutoff)

    def _decay(self, agent_id: str) -> None:
        """Apply exponential decay to the agent's anomaly score."""
        now = time.time()
        last = self._last_updated.get(agent_id, now)
        elapsed = now - last
        if elapsed > 0 and agent_id not in self._quarantined:
            decay = 0.5 ** (elapsed / self.DECAY_HALF_LIFE)
            self._scores[agent_id] *= decay
        self._last_updated[agent_id] = now


# ── Policy Engine ─────────────────────────────────────────────────────────────

class ZeroTrustPolicyEngine:
    """Central policy authority for all agent actions.

    Attributes:
        agent_permissions: Maps agent_id → allowed actions.
        tool_access_matrix: Maps agent_id → allowed tools.
        risk_monitor: Live anomaly tracking per agent.
    """

    def __init__(
        self,
        agent_permissions: dict[str, set[str]] | None = None,
        tool_access_matrix: dict[str, set[str]] | None = None,
    ) -> None:
        self.agent_permissions = agent_permissions or dict(DEFAULT_AGENT_PERMISSIONS)
        self.tool_access_matrix = tool_access_matrix or dict(DEFAULT_TOOL_MATRIX)
        self.risk_monitor = AgentRiskMonitor()
        self._contract_access: dict[str, list[float]] = defaultdict(list)  # hash → timestamps
        self._lock = threading.Lock()

    def evaluate_request(
        self,
        agent_id: str,
        action: str,
        context: dict[str, Any],
    ) -> PolicyResult:
        """Evaluate whether agent_id may perform action given context.

        Context keys recognised:
          - tool: str — specific tool being requested
          - contract_hash: str — hash of the code being analysed
          - static_risk_score: int — score from static analysis (0-100)
          - dynamic_risk_score: int — score from dynamic analysis (0-100)
          - anomaly_score: float — override (normally read from risk_monitor)

        Returns:
            PolicyResult with decision ALLOW / MODIFY / BLOCK.

        Raises:
            AgentQuarantinedError: If the agent is quarantined.
        """
        cfg = get_zt_config()

        # Bypass
        if not cfg.enabled:
            return PolicyResult(PolicyDecision.ALLOW, "zero_trust_disabled")

        # ── Check quarantine ──────────────────────────────────────────────────
        if self.risk_monitor.is_quarantined(agent_id):
            audit_log(
                "policy.quarantined_agent_blocked",
                "quarantined",
                {"agent": agent_id, "action": action},
                agent_id=agent_id,
            )
            raise AgentQuarantinedError(
                f"Agent {agent_id!r} is quarantined — contact administrator"
            )

        # ── Unknown agent ─────────────────────────────────────────────────────
        if agent_id not in KNOWN_AGENTS:
            result = PolicyResult(PolicyDecision.BLOCK, f"Unknown agent {agent_id!r}")
            self._log_decision(agent_id, action, context, result)
            return result

        # ── Circuit breaker ───────────────────────────────────────────────────
        recent = self.risk_monitor.recent_suspicious_count(
            agent_id, cfg.circuit_breaker_window_seconds
        )
        if recent >= cfg.circuit_breaker_threshold:
            self.risk_monitor.quarantine(agent_id)
            audit_log(
                "policy.circuit_breaker_tripped",
                "quarantined",
                {"agent": agent_id, "recent_suspicious": recent},
                agent_id=agent_id,
            )
            raise AgentQuarantinedError(
                f"Circuit breaker tripped for {agent_id!r} after {recent} suspicious events"
            )

        # ── Anomaly score ─────────────────────────────────────────────────────
        anomaly_score = context.get("anomaly_score", self.risk_monitor.get_score(agent_id))
        if anomaly_score >= cfg.anomaly_score_quarantine_threshold:
            self.risk_monitor.quarantine(agent_id)
            result = PolicyResult(
                PolicyDecision.BLOCK,
                f"Anomaly score {anomaly_score:.2f} ≥ quarantine threshold "
                f"{cfg.anomaly_score_quarantine_threshold}",
            )
            self._log_decision(agent_id, action, context, result)
            return result

        # ── Action permission check ───────────────────────────────────────────
        allowed_actions = self.agent_permissions.get(agent_id, set())
        if action not in allowed_actions:
            result = PolicyResult(
                PolicyDecision.BLOCK,
                f"Agent {agent_id!r} is not permitted to perform action {action!r}",
            )
            self._log_decision(agent_id, action, context, result)
            return result

        # ── Tool permission check ─────────────────────────────────────────────
        if "tool" in context:
            tool = context["tool"]
            allowed_tools = self.tool_access_matrix.get(agent_id, set())
            if tool not in allowed_tools:
                result = PolicyResult(
                    PolicyDecision.BLOCK,
                    f"Agent {agent_id!r} is not permitted to use tool {tool!r}",
                )
                self._log_decision(agent_id, action, context, result)
                return result

        # ── Repeated contract analysis guard ─────────────────────────────────
        contract_hash = context.get("contract_hash")
        if contract_hash:
            is_suspicious = self._check_contract_frequency(contract_hash, cfg)
            if is_suspicious:
                self.risk_monitor.record_suspicious(agent_id, 0.15)
                result = PolicyResult(
                    PolicyDecision.MODIFY,
                    f"Contract {contract_hash[:16]}… analysed >{cfg.max_same_contract_per_hour}× "
                    f"in 1 h — rate-throttling agent",
                    modified_permissions={"rate_limited": True},
                )
                self._log_decision(agent_id, action, context, result)
                return result

        # ── Risk score delta alert ────────────────────────────────────────────
        static = context.get("static_risk_score")
        dynamic = context.get("dynamic_risk_score")
        if static is not None and dynamic is not None:
            delta = abs(int(static) - int(dynamic))
            if delta > cfg.risk_score_delta_alert:
                audit_log(
                    "policy.risk_score_delta_alert",
                    "allowed",
                    {
                        "agent": agent_id,
                        "static": static,
                        "dynamic": dynamic,
                        "delta": delta,
                    },
                    agent_id=agent_id,
                )
                self.risk_monitor.record_suspicious(agent_id, 0.1)
                result = PolicyResult(
                    PolicyDecision.MODIFY,
                    f"Static/Dynamic risk delta {delta}% exceeds alert threshold "
                    f"{cfg.risk_score_delta_alert}% — deep audit mode",
                    modified_permissions={"deep_audit": True, "static": static, "dynamic": dynamic},
                )
                self._log_decision(agent_id, action, context, result)
                return result

        # ── Elevated but not critical anomaly: restrict tools ─────────────────
        if anomaly_score >= cfg.anomaly_score_restrict_threshold:
            allowed_tools = self.tool_access_matrix.get(agent_id, set())
            safe_tools = {t for t in allowed_tools if t not in {"detect_sast", "run_exec"}}
            result = PolicyResult(
                PolicyDecision.MODIFY,
                f"Elevated anomaly score {anomaly_score:.2f} — restricting to safe tools only",
                modified_permissions={"allowed_tools": list(safe_tools)},
            )
            self._log_decision(agent_id, action, context, result)
            return result

        # ── All clear ─────────────────────────────────────────────────────────
        self.risk_monitor.record_normal(agent_id)
        result = PolicyResult(PolicyDecision.ALLOW, "All checks passed")
        self._log_decision(agent_id, action, context, result)
        return result

    def check_inter_agent_coherence(
        self,
        security_score: int | None,
        best_practices_score: int | None,
        analysis_id: str = "unknown",
    ) -> Optional[str]:
        """Detect incoherence between Security and Best-Practices agents.

        Returns a warning string if a deep audit is required, else None.
        """
        if security_score is None or best_practices_score is None:
            return None
        delta = abs(security_score - best_practices_score)
        cfg = get_zt_config()
        if delta > cfg.risk_score_delta_alert:
            msg = (
                f"Inter-agent coherence alert: security={security_score} "
                f"best_practices={best_practices_score} delta={delta}% — Deep Audit"
            )
            audit_log(
                "policy.inter_agent_incoherence",
                "allowed",
                {"analysis_id": analysis_id, "delta": delta,
                 "security": security_score, "bp": best_practices_score},
            )
            return msg
        return None

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _check_contract_frequency(self, contract_hash: str, cfg: Any) -> bool:
        """Return True if this contract hash exceeds the hourly analysis limit."""
        now = time.time()
        cutoff = now - 3600
        with self._lock:
            timestamps = self._contract_access[contract_hash]
            # Keep only recent timestamps
            timestamps[:] = [t for t in timestamps if t > cutoff]
            timestamps.append(now)
            return len(timestamps) > cfg.max_same_contract_per_hour

    def _log_decision(
        self,
        agent_id: str,
        action: str,
        context: dict[str, Any],
        result: PolicyResult,
    ) -> None:
        outcome_map = {
            PolicyDecision.ALLOW:  "allowed",
            PolicyDecision.MODIFY: "modified",
            PolicyDecision.BLOCK:  "blocked",
        }
        audit_log(
            f"policy.{result.decision.value}",
            outcome_map[result.decision],  # type: ignore[arg-type]
            {
                "action": action,
                "reason": result.reason,
                "modified": result.modified_permissions,
                "ctx_keys": list(context.keys()),
            },
            agent_id=agent_id,
        )


# ── Global singleton ──────────────────────────────────────────────────────────
_engine: ZeroTrustPolicyEngine | None = None


def get_policy_engine() -> ZeroTrustPolicyEngine:
    """Return the global ZeroTrustPolicyEngine singleton."""
    global _engine
    if _engine is None:
        _engine = ZeroTrustPolicyEngine()
    return _engine
