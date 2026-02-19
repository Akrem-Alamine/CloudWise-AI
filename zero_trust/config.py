"""Centralised configuration for the Zero-Trust security layer.

All tuneable constants live here so operators can adjust thresholds
without touching business logic.  Values can be overridden via
environment variables (ZT_ prefix) using pydantic-settings.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class ZeroTrustConfig(BaseSettings):
    """All Zero-Trust settings with sensible production defaults."""

    model_config = SettingsConfigDict(
        env_prefix="ZT_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Global ─────────────────────────────────────────────────────────────
    enabled: bool = True
    """Set to False to disable all Zero-Trust checks (test/dev bypass)."""

    bypass_in_tests: bool = True
    """If True and APP_ENV==test, skip enforcement (still log)."""

    # ── Level 1 — Input Validation ─────────────────────────────────────────
    max_file_size_bytes: int = 52_428_800          # 50 MB
    max_code_content_bytes: int = 5_242_880        # 5 MB
    allowed_mime_types: list[str] = ["application/zip", "application/x-zip-compressed"]
    rate_limit_ip_per_minute: int = 10
    rate_limit_user_per_minute: int = 5
    rate_limit_window_seconds: int = 60

    # ── Level 2 — Message Security ─────────────────────────────────────────
    message_max_age_seconds: int = 30
    nonce_store_ttl_seconds: int = 300             # Keep nonces 5 min to block replays
    key_size_bits: int = 2048

    # ── Level 3 — Policy Engine ─────────────────────────────────────────────
    anomaly_score_restrict_threshold: float = 0.7
    anomaly_score_quarantine_threshold: float = 0.9
    max_same_contract_per_hour: int = 3
    risk_score_delta_alert: int = 40               # % difference static vs dynamic
    circuit_breaker_threshold: int = 3             # Suspicious responses before quarantine
    circuit_breaker_window_seconds: int = 300

    # ── Level 4 — Sandbox Execution ────────────────────────────────────────
    sandbox_timeout_seconds: int = 30
    sandbox_memory_limit_mb: int = 256
    sandbox_cpu_percent: float = 50.0
    use_docker_sandbox: bool = False               # Auto-detected at runtime

    # ── Level 5 — RAG Integrity ─────────────────────────────────────────────
    rag_min_similarity_threshold: float = 0.65
    rag_cross_validate_above: float = 0.95         # Require 2nd source above this
    rag_max_sources_to_check: int = 5

    # ── Audit Logger ───────────────────────────────────────────────────────
    audit_log_file: str = "logs/zero_trust_audit.jsonl"
    audit_log_level: str = "INFO"


# Singleton ─────────────────────────────────────────────────────────────────
_config: ZeroTrustConfig | None = None


def get_zt_config() -> ZeroTrustConfig:
    """Return the cached ZeroTrustConfig singleton."""
    global _config
    if _config is None:
        _config = ZeroTrustConfig()
    return _config
