"""Custom exceptions for the Zero-Trust security layer."""


class ZeroTrustError(Exception):
    """Base exception for all Zero-Trust errors."""


class ValidationError(ZeroTrustError):
    """Input validation failed (Level 1)."""


class RateLimitError(ZeroTrustError):
    """Rate limit exceeded (Level 1)."""


class MessageSecurityError(ZeroTrustError):
    """Inter-agent message security failure (Level 2)."""


class ReplayAttackError(MessageSecurityError):
    """Nonce already seen — replay attack detected (Level 2)."""


class SignatureError(MessageSecurityError):
    """Message signature invalid (Level 2)."""


class MessageExpiredError(MessageSecurityError):
    """Message timestamp too old (Level 2)."""


class PolicyBlockedError(ZeroTrustError):
    """Policy engine blocked the action (Level 3)."""


class AgentQuarantinedError(ZeroTrustError):
    """Agent has been quarantined due to suspicious behaviour (Level 3)."""


class SandboxError(ZeroTrustError):
    """Sandbox execution failure (Level 4)."""


class SandboxTimeoutError(SandboxError):
    """Execution exceeded allowed timeout (Level 4)."""


class SandboxMemoryError(SandboxError):
    """Execution exceeded memory limit (Level 4)."""


class SandboxDangerousActivityError(SandboxError):
    """Dangerous behaviour detected during execution (Level 4)."""


class RAGIntegrityError(ZeroTrustError):
    """RAG dataset integrity check failed (Level 5)."""


class LowConfidenceError(RAGIntegrityError):
    """Similarity score below minimum threshold (Level 5)."""
