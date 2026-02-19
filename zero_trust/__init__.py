"""Zero-Trust security layer for CloudWise AI.

Five levels of Zero-Trust enforcement:
  Level 1 — Input validation       (zero_trust.input_validator)
  Level 2 — Message signing        (zero_trust.message_security)
  Level 3 — Policy engine          (zero_trust.policy_engine)
  Level 4 — Sandbox execution      (zero_trust.sandbox_executor)
  Level 5 — RAG integrity          (zero_trust.rag_integrity)

Quick access:
    from zero_trust import validate_upload, get_policy_engine, get_sandbox

Bypass mode (tests / development):
    Set ZT_ENABLED=false in .env  OR  ZT_BYPASS_IN_TESTS=true
"""

from zero_trust.config import ZeroTrustConfig, get_zt_config
from zero_trust.exceptions import (
    AgentQuarantinedError,
    LowConfidenceError,
    MessageExpiredError,
    MessageSecurityError,
    PolicyBlockedError,
    RAGIntegrityError,
    RateLimitError,
    ReplayAttackError,
    SandboxError,
    SandboxTimeoutError,
    SignatureError,
    ValidationError,
    ZeroTrustError,
)
from zero_trust.input_validator import ValidationResult, validate_code_text, validate_upload
from zero_trust.policy_engine import (
    PolicyDecision,
    PolicyResult,
    ZeroTrustPolicyEngine,
    get_policy_engine,
)
from zero_trust.sandbox_executor import ExecutionResult, SandboxExecutor, get_sandbox

__all__ = [
    # Config
    "ZeroTrustConfig",
    "get_zt_config",
    # Exceptions
    "ZeroTrustError",
    "ValidationError",
    "RateLimitError",
    "MessageSecurityError",
    "ReplayAttackError",
    "SignatureError",
    "MessageExpiredError",
    "PolicyBlockedError",
    "AgentQuarantinedError",
    "SandboxError",
    "SandboxTimeoutError",
    "RAGIntegrityError",
    "LowConfidenceError",
    # Level 1
    "ValidationResult",
    "validate_upload",
    "validate_code_text",
    # Level 3
    "PolicyDecision",
    "PolicyResult",
    "ZeroTrustPolicyEngine",
    "get_policy_engine",
    # Level 4
    "ExecutionResult",
    "SandboxExecutor",
    "get_sandbox",
]
