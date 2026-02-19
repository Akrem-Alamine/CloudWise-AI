"""Unit tests for Zero-Trust Level 3 — Policy Engine."""

import pytest

from zero_trust.config import ZeroTrustConfig
from zero_trust.exceptions import AgentQuarantinedError
from zero_trust.policy_engine import (
    AgentRiskMonitor,
    PolicyDecision,
    ZeroTrustPolicyEngine,
)


@pytest.fixture(autouse=True)
def zt_enabled(monkeypatch):
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True)
    yield
    cfg_mod._config = None

@pytest.fixture()
def engine():
    return ZeroTrustPolicyEngine()


# ── Basic allow / block ───────────────────────────────────────────────────────

def test_known_agent_allowed_action(engine):
    result = engine.evaluate_request("planner", "decompose_request", {})
    assert result.decision == PolicyDecision.ALLOW

def test_unknown_agent_blocked(engine):
    result = engine.evaluate_request("rogue_agent", "do_stuff", {})
    assert result.decision == PolicyDecision.BLOCK

def test_forbidden_action_blocked(engine):
    result = engine.evaluate_request("planner", "write_report", {})
    assert result.decision == PolicyDecision.BLOCK

def test_forbidden_tool_blocked(engine):
    result = engine.evaluate_request("planner", "call_llm", {"tool": "detect_secrets"})
    assert result.decision == PolicyDecision.BLOCK

def test_allowed_tool_passes(engine):
    result = engine.evaluate_request("security_analyst", "run_static_scan", {"tool": "detect_sast"})
    assert result.decision == PolicyDecision.ALLOW


# ── Anomaly score ─────────────────────────────────────────────────────────────

def test_high_anomaly_restricts_tools(engine):
    engine.risk_monitor._scores["security_analyst"] = 0.75
    engine.risk_monitor._last_updated["security_analyst"] = __import__("time").time()
    result = engine.evaluate_request("security_analyst", "run_static_scan", {})
    assert result.decision == PolicyDecision.MODIFY
    assert result.modified_permissions is not None

def test_critical_anomaly_blocks_and_quarantines(engine):
    engine.risk_monitor._scores["security_analyst"] = 0.95
    engine.risk_monitor._last_updated["security_analyst"] = __import__("time").time()
    result = engine.evaluate_request("security_analyst", "run_static_scan", {})
    assert result.decision == PolicyDecision.BLOCK
    assert engine.risk_monitor.is_quarantined("security_analyst")

def test_quarantined_agent_raises(engine):
    engine.risk_monitor.quarantine("critic")
    with pytest.raises(AgentQuarantinedError):
        engine.evaluate_request("critic", "read_results", {})


# ── Risk score delta ──────────────────────────────────────────────────────────

def test_risk_delta_triggers_deep_audit(engine):
    result = engine.evaluate_request(
        "critic", "read_results",
        {"static_risk_score": 10, "dynamic_risk_score": 95}
    )
    assert result.decision == PolicyDecision.MODIFY
    assert result.modified_permissions["deep_audit"] is True

def test_small_risk_delta_allows(engine):
    result = engine.evaluate_request(
        "critic", "read_results",
        {"static_risk_score": 50, "dynamic_risk_score": 60}
    )
    assert result.decision == PolicyDecision.ALLOW


# ── Circuit breaker ───────────────────────────────────────────────────────────

def test_circuit_breaker_trips_after_threshold():
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True, circuit_breaker_threshold=2)
    engine = ZeroTrustPolicyEngine()
    # Inject suspicious events
    for _ in range(3):
        engine.risk_monitor.record_suspicious("best_practices_auditor", 0.1)
    with pytest.raises(AgentQuarantinedError):
        engine.evaluate_request("best_practices_auditor", "run_lint", {})
    cfg_mod._config = None


# ── AgentRiskMonitor ──────────────────────────────────────────────────────────

def test_risk_monitor_decay():
    import time
    monitor = AgentRiskMonitor()
    monitor._scores["x"] = 0.8
    monitor._last_updated["x"] = time.time() - 600  # 10 min ago
    score = monitor.get_score("x")
    assert score < 0.8  # Decayed

def test_risk_monitor_quarantine_clears():
    monitor = AgentRiskMonitor()
    monitor.quarantine("y")
    assert monitor.is_quarantined("y")
    monitor.clear_quarantine("y")
    assert not monitor.is_quarantined("y")


# ── Coherence check ───────────────────────────────────────────────────────────

def test_coherence_incoherence_detected(engine):
    msg = engine.check_inter_agent_coherence(10, 90)
    assert msg is not None
    assert "Deep Audit" in msg

def test_coherence_passes_when_close(engine):
    msg = engine.check_inter_agent_coherence(55, 65)
    assert msg is None
