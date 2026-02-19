"""Zero-Trust Level 2 — Inter-Agent Message Signing & Verification.

Every message exchanged between agents is:
  1. Given a unique one-time nonce (UUID4)
  2. Timestamped (UTC)
  3. SHA-256 hashed (payload integrity)
  4. RSA-2048 signed with the sender's private key
  5. Verified by the receiver against the sender's registered public key
  6. Checked for replay attacks (nonce store with TTL)
  7. Checked for message freshness (max 30 s old)

Usage:
    # Sender side
    msg = sign_message("planner", {"plan": ...}, private_key_pem)

    # Receiver side
    verified_payload = verify_message(msg, registry)

    # Decorator
    @require_signed_message(registry)
    async def handle(message: AgentMessage): ...
"""

import functools
import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Callable

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey

from zero_trust.audit_logger import audit_log
from zero_trust.config import get_zt_config
from zero_trust.exceptions import (
    MessageExpiredError,
    MessageSecurityError,
    ReplayAttackError,
    SignatureError,
)

# ── Agent Message ─────────────────────────────────────────────────────────────

@dataclass
class AgentMessage:
    """Signed envelope for inter-agent communication.

    Attributes:
        agent_id: Identifier of the sending agent.
        payload: JSON-serialisable message body.
        timestamp: Unix timestamp (UTC) at signing time.
        nonce: One-time UUID4 to prevent replay attacks.
        payload_hash: SHA-256 hex digest of the serialised payload.
        signature: RSA-PKCS1v15 signature of payload_hash (hex).
    """

    agent_id: str
    payload: dict[str, Any]
    timestamp: float = field(default_factory=lambda: time.time())
    nonce: str = field(default_factory=lambda: str(uuid.uuid4()))
    payload_hash: str = ""
    signature: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "payload": self.payload,
            "timestamp": self.timestamp,
            "nonce": self.nonce,
            "payload_hash": self.payload_hash,
            "signature": self.signature,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AgentMessage":
        return cls(
            agent_id=d["agent_id"],
            payload=d["payload"],
            timestamp=d["timestamp"],
            nonce=d["nonce"],
            payload_hash=d["payload_hash"],
            signature=d["signature"],
        )


# ── Nonce Store ───────────────────────────────────────────────────────────────

class AgentNonceStore:
    """Thread-safe in-memory set of seen nonces with TTL expiry.

    Expired entries are purged lazily on every insert to keep memory bounded.
    """

    def __init__(self, ttl_seconds: int | None = None) -> None:
        cfg = get_zt_config()
        self._ttl = ttl_seconds or cfg.nonce_store_ttl_seconds
        self._store: dict[str, float] = {}   # nonce → expiry timestamp
        self._lock = threading.Lock()

    def _purge_expired(self) -> None:
        now = time.time()
        expired = [k for k, v in self._store.items() if v < now]
        for k in expired:
            del self._store[k]

    def check_and_add(self, nonce: str) -> None:
        """Register nonce. Raises ReplayAttackError if already seen.

        Args:
            nonce: The nonce string from an AgentMessage.

        Raises:
            ReplayAttackError: If this nonce was used before.
        """
        now = time.time()
        with self._lock:
            self._purge_expired()
            if nonce in self._store:
                raise ReplayAttackError(f"Replay attack detected — nonce {nonce!r} already used")
            self._store[nonce] = now + self._ttl


# ── Key Registry ──────────────────────────────────────────────────────────────

class AgentKeyRegistry:
    """Registry mapping agent_id → RSA public key.

    Keys are registered at application start-up; the registry is immutable
    at runtime to prevent key-injection attacks.
    """

    def __init__(self) -> None:
        self._keys: dict[str, RSAPublicKey] = {}
        self._lock = threading.Lock()
        self._frozen = False

    def register(self, agent_id: str, public_key_pem: str | bytes) -> None:
        """Register an agent's public key (PEM format).

        Raises:
            RuntimeError: If the registry has been frozen.
        """
        if self._frozen:
            raise RuntimeError("Key registry is frozen — cannot register new agents at runtime")
        pub = serialization.load_pem_public_key(
            public_key_pem if isinstance(public_key_pem, bytes) else public_key_pem.encode()
        )
        with self._lock:
            self._keys[agent_id] = pub  # type: ignore[assignment]

    def freeze(self) -> None:
        """Prevent further key registration (call after startup)."""
        self._frozen = True

    def get(self, agent_id: str) -> RSAPublicKey:
        """Return the public key for an agent.

        Raises:
            MessageSecurityError: If agent_id is not registered.
        """
        with self._lock:
            key = self._keys.get(agent_id)
        if key is None:
            raise MessageSecurityError(f"No public key registered for agent {agent_id!r}")
        return key

    def is_registered(self, agent_id: str) -> bool:
        with self._lock:
            return agent_id in self._keys


# ── Key Generation Helper ─────────────────────────────────────────────────────

def generate_agent_keypair() -> tuple[str, str]:
    """Generate an RSA-2048 keypair for an agent.

    Returns:
        (private_key_pem, public_key_pem) as strings.
    """
    cfg = get_zt_config()
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=cfg.key_size_bits,
    )
    priv_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    pub_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return priv_pem, pub_pem


# ── Sign / Verify ─────────────────────────────────────────────────────────────

def sign_message(
    agent_id: str,
    payload: dict[str, Any],
    private_key_pem: str | bytes,
) -> AgentMessage:
    """Create a signed AgentMessage from a payload dict.

    Args:
        agent_id: Sending agent identifier.
        payload: JSON-serialisable message body.
        private_key_pem: PEM-encoded RSA private key of the sender.

    Returns:
        AgentMessage with hash and signature populated.
    """
    private_key: RSAPrivateKey = serialization.load_pem_private_key(  # type: ignore[assignment]
        private_key_pem if isinstance(private_key_pem, bytes) else private_key_pem.encode(),
        password=None,
    )

    payload_json = json.dumps(payload, sort_keys=True, default=str)
    payload_hash = hashlib.sha256(payload_json.encode()).hexdigest()

    signature_bytes = private_key.sign(
        payload_hash.encode(),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )

    msg = AgentMessage(
        agent_id=agent_id,
        payload=payload,
        payload_hash=payload_hash,
        signature=signature_bytes.hex(),
    )

    audit_log(
        "message.signed",
        "allowed",
        {"nonce": msg.nonce, "hash": payload_hash},
        agent_id=agent_id,
    )
    return msg


def verify_message(
    message: AgentMessage,
    registry: AgentKeyRegistry,
    nonce_store: AgentNonceStore,
) -> dict[str, Any]:
    """Verify a signed AgentMessage and return its payload.

    Performs these checks in order:
      1. Agent is registered
      2. Timestamp not older than max_age_seconds
      3. Nonce not previously seen (anti-replay)
      4. Payload hash matches declared hash
      5. Signature is valid

    Args:
        message: The AgentMessage to verify.
        registry: Key registry for looking up the sender's public key.
        nonce_store: Nonce store for replay detection.

    Returns:
        The verified payload dict.

    Raises:
        MessageSecurityError / subclasses on any verification failure.
    """
    cfg = get_zt_config()

    # Bypass mode
    if not cfg.enabled:
        return message.payload

    # 1 — Agent registered?
    public_key = registry.get(message.agent_id)   # raises if unknown

    # 2 — Freshness
    age = time.time() - message.timestamp
    if age > cfg.message_max_age_seconds or age < -5:  # -5s clock skew tolerance
        raise MessageExpiredError(
            f"Message from {message.agent_id!r} is {age:.1f}s old "
            f"(max {cfg.message_max_age_seconds}s)"
        )

    # 3 — Anti-replay
    nonce_store.check_and_add(message.nonce)      # raises ReplayAttackError if dup

    # 4 — Payload integrity
    payload_json = json.dumps(message.payload, sort_keys=True, default=str)
    expected_hash = hashlib.sha256(payload_json.encode()).hexdigest()
    if message.payload_hash != expected_hash:
        raise MessageSecurityError(
            f"Payload hash mismatch for agent {message.agent_id!r}: "
            f"declared={message.payload_hash} computed={expected_hash}"
        )

    # 5 — Signature
    try:
        public_key.verify(
            bytes.fromhex(message.signature),
            message.payload_hash.encode(),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except Exception as exc:
        audit_log(
            "message.signature_invalid",
            "blocked",
            {"nonce": message.nonce, "agent": message.agent_id, "error": str(exc)},
            agent_id=message.agent_id,
        )
        raise SignatureError(f"Invalid signature from agent {message.agent_id!r}") from exc

    audit_log(
        "message.verified",
        "allowed",
        {"nonce": message.nonce, "hash": message.payload_hash},
        agent_id=message.agent_id,
    )
    return message.payload


# ── Decorator ─────────────────────────────────────────────────────────────────

def require_signed_message(
    registry: AgentKeyRegistry,
    nonce_store: AgentNonceStore,
) -> Callable:
    """Decorator that verifies the first AgentMessage argument before calling the function.

    Usage:
        @require_signed_message(registry, nonce_store)
        async def handle_result(message: AgentMessage) -> None:
            ...  # message.payload is guaranteed authentic
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(message: AgentMessage, *args: Any, **kwargs: Any) -> Any:
            verify_message(message, registry, nonce_store)
            return await fn(message, *args, **kwargs)
        return wrapper
    return decorator


# ── Global singletons (lazy) ──────────────────────────────────────────────────
# Applications should populate these at startup.

_global_nonce_store: AgentNonceStore | None = None
_global_registry: AgentKeyRegistry | None = None


def get_global_nonce_store() -> AgentNonceStore:
    global _global_nonce_store
    if _global_nonce_store is None:
        _global_nonce_store = AgentNonceStore()
    return _global_nonce_store


def get_global_registry() -> AgentKeyRegistry:
    global _global_registry
    if _global_registry is None:
        _global_registry = AgentKeyRegistry()
    return _global_registry
