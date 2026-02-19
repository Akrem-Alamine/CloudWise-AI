"""Zero-Trust Level 1 — API Input Validation.

Validates every uploaded file before it touches the analysis pipeline:
  1. Real MIME-type check (magic bytes, not file extension)
  2. Configurable maximum file size
  3. SHA-256 fingerprint of the raw bytes
  4. Dangerous pattern detection (Solidity + generic)
  5. Per-IP and per-user-ID rate limiting
  6. User-scoped namespace UUID for isolation
  7. Structured audit log entry on every attempt

Usage:
    result = await validate_upload(
        file_bytes=raw_bytes,
        filename="contract.sol",
        user_id="uuid-...",
        ip_address="1.2.3.4",
    )
    if not result.is_valid:
        raise HTTPException(400, result.rejection_reason)
"""

import hashlib
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from zero_trust.audit_logger import audit_log
from zero_trust.config import get_zt_config
from zero_trust.exceptions import RateLimitError, ValidationError

# ── Magic-byte signatures ────────────────────────────────────────────────────
_MAGIC: dict[bytes, str] = {
    b"PK\x03\x04": "application/zip",
    b"PK\x05\x06": "application/zip",          # Empty ZIP
    b"PK\x07\x08": "application/zip",          # Spanned ZIP
    b"\x1f\x8b": "application/gzip",
    b"%PDF": "application/pdf",
    b"\x7fELF": "application/x-elf",
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG": "image/png",
    b"GIF8": "image/gif",
    b"MZ": "application/x-dosexec",            # Windows PE / exe
}

# ── Dangerous code patterns ───────────────────────────────────────────────────
# Solidity-specific
_SOLIDITY_DANGEROUS: list[tuple[str, str]] = [
    (r"\bassembly\s*\{", "solidity.inline_assembly"),
    (r"\bdelegatecall\b", "solidity.delegatecall"),
    (r"\bselfdestruct\s*\(", "solidity.selfdestruct"),
    (r"\btx\.origin\b", "solidity.tx_origin"),
    (r"\bsuicide\s*\(", "solidity.suicide_alias"),
    (r"\bcallcode\b", "solidity.callcode_deprecated"),
]
# Generic dangerous patterns (any language)
_GENERIC_DANGEROUS: list[tuple[str, str]] = [
    (r"\beval\s*\(", "generic.eval"),
    (r"\bexec\s*\(", "generic.exec"),
    (r"__import__\s*\(", "generic.dynamic_import"),
    (r"subprocess\.(Popen|call|run)\s*\(.*shell\s*=\s*True", "generic.shell_injection"),
    (r"os\.system\s*\(", "generic.os_system"),
    (r"SELECT\s+.+\s+FROM\s+.+WHERE\s+.+=\s*['\"]?\s*\+", "generic.sql_injection"),
    (r"password\s*=\s*['\"][^'\"]{4,}['\"]", "generic.hardcoded_password"),
    (r"(SECRET|API_KEY|TOKEN)\s*=\s*['\"][A-Za-z0-9+/=_\-]{8,}['\"]", "generic.hardcoded_secret"),
    # Infinite loop detection
    (r"while\s*\(\s*true\s*\)", "generic.infinite_loop_while_true"),
    (r"while\s*True\s*:", "generic.infinite_loop_while_true"),
    (r"for\s*\(;\s*;\s*\)", "generic.infinite_loop_for"),
]

_COMPILED_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(pat, re.IGNORECASE | re.MULTILINE), tag)
    for pat, tag in (_SOLIDITY_DANGEROUS + _GENERIC_DANGEROUS)
]

# ── Rate limiting ─────────────────────────────────────────────────────────────
@dataclass
class _Bucket:
    count: int = 0
    window_start: float = field(default_factory=time.time)

_ip_buckets: dict[str, _Bucket] = {}
_user_buckets: dict[str, _Bucket] = {}
_rl_lock = threading.Lock()


def _check_rate_limit(key: str, store: dict[str, _Bucket], limit: int, window: int) -> None:
    """Raise RateLimitError if key has exceeded limit within window seconds."""
    now = time.time()
    with _rl_lock:
        bucket = store.setdefault(key, _Bucket(window_start=now))
        if now - bucket.window_start > window:
            bucket.count = 0
            bucket.window_start = now
        bucket.count += 1
        if bucket.count > limit:
            raise RateLimitError(
                f"Rate limit exceeded for {key}: {bucket.count}/{limit} "
                f"in {window}s window"
            )


# ── Result dataclass ──────────────────────────────────────────────────────────
@dataclass
class ValidationResult:
    """Full result of an input validation attempt."""
    is_valid: bool
    file_hash: str                         # SHA-256 hex digest
    user_namespace: str                    # UUID namespace for isolation
    detected_mime: str                     # Detected MIME type from magic bytes
    detected_patterns: list[str]           # List of matched pattern tags
    risk_flags: list[str]                  # Human-readable risk descriptions
    rejection_reason: Optional[str] = None


# ── Public API ────────────────────────────────────────────────────────────────
async def validate_upload(
    file_bytes: bytes,
    filename: str,
    user_id: str,
    ip_address: str = "unknown",
) -> ValidationResult:
    """Validate an uploaded file through all Level-1 Zero-Trust checks.

    Args:
        file_bytes: Raw bytes of the uploaded file.
        filename: Original filename (used only for logging).
        user_id: Authenticated user UUID for namespace isolation.
        ip_address: Client IP for rate limiting.

    Returns:
        ValidationResult — inspect `is_valid` and `rejection_reason`.

    Raises:
        RateLimitError: If IP or user exceeds configured rate limits.
    """
    cfg = get_zt_config()

    # Zero-Trust bypass for disabled mode
    if not cfg.enabled:
        return ValidationResult(
            is_valid=True,
            file_hash=_sha256(file_bytes),
            user_namespace=str(uuid.uuid5(uuid.NAMESPACE_DNS, user_id)),
            detected_mime="bypassed",
            detected_patterns=[],
            risk_flags=[],
        )

    # 1 — Rate limiting (raises on breach)
    try:
        _check_rate_limit(ip_address, _ip_buckets, cfg.rate_limit_ip_per_minute, cfg.rate_limit_window_seconds)
        _check_rate_limit(user_id, _user_buckets, cfg.rate_limit_user_per_minute, cfg.rate_limit_window_seconds)
    except RateLimitError as exc:
        audit_log(
            "input.rate_limit_exceeded",
            "blocked",
            {"filename": filename, "reason": str(exc)},
            user_id=user_id,
            ip_address=ip_address,
        )
        raise

    # 2 — File size
    file_hash = _sha256(file_bytes)
    user_namespace = str(uuid.uuid5(uuid.NAMESPACE_DNS, user_id))

    if len(file_bytes) > cfg.max_file_size_bytes:
        reason = f"File size {len(file_bytes)} exceeds maximum {cfg.max_file_size_bytes} bytes"
        _emit(False, filename, user_id, ip_address, file_hash, [], [reason], reason)
        return ValidationResult(False, file_hash, user_namespace, "unknown", [], [reason], reason)

    # 3 — Real MIME type detection
    detected_mime = _detect_mime(file_bytes)
    risk_flags: list[str] = []
    detected_patterns: list[str] = []

    if detected_mime not in cfg.allowed_mime_types:
        # Non-ZIP files: we accept plain text/source but flag binary executables
        if detected_mime in ("application/x-elf", "application/x-dosexec"):
            reason = f"Executable binary detected ({detected_mime}) — rejected"
            _emit(False, filename, user_id, ip_address, file_hash, [], [reason], reason)
            return ValidationResult(False, file_hash, user_namespace, detected_mime, [], [reason], reason)
        if detected_mime.startswith("image/"):
            reason = f"Image file detected ({detected_mime}) — not analysable code"
            _emit(False, filename, user_id, ip_address, file_hash, [], [reason], reason)
            return ValidationResult(False, file_hash, user_namespace, detected_mime, [], [reason], reason)
        # Otherwise treat as plain text/source code
        risk_flags.append(f"Non-standard MIME: {detected_mime}")

    # 4 — Dangerous pattern scan
    text = file_bytes.decode("utf-8", errors="ignore")
    for pattern, tag in _COMPILED_PATTERNS:
        matches = pattern.findall(text)
        if matches:
            detected_patterns.append(tag)
            risk_flags.append(f"Dangerous pattern [{tag}] found ({len(matches)} occurrence(s))")

    # File is structurally valid (we accept even dangerous patterns — callers decide)
    outcome = "allowed" if not risk_flags else "allowed"  # We log risk but don't block by default
    _emit(True, filename, user_id, ip_address, file_hash, detected_patterns, risk_flags, None)

    return ValidationResult(
        is_valid=True,
        file_hash=file_hash,
        user_namespace=user_namespace,
        detected_mime=detected_mime,
        detected_patterns=detected_patterns,
        risk_flags=risk_flags,
    )


def validate_code_text(
    code_text: str,
    user_id: str,
    ip_address: str = "unknown",
) -> ValidationResult:
    """Validate already-extracted code content (after ZIP extraction / repo clone).

    Same pattern detection as validate_upload but without MIME/size checks.
    """
    cfg = get_zt_config()
    file_hash = hashlib.sha256(code_text.encode()).hexdigest()
    user_namespace = str(uuid.uuid5(uuid.NAMESPACE_DNS, user_id))

    if not cfg.enabled:
        return ValidationResult(True, file_hash, user_namespace, "text/plain", [], [])

    risk_flags: list[str] = []
    detected_patterns: list[str] = []

    if len(code_text.encode()) > cfg.max_code_content_bytes:
        risk_flags.append(
            f"Code content {len(code_text.encode())} bytes exceeds soft limit "
            f"{cfg.max_code_content_bytes} bytes — analysis may be truncated"
        )

    for pattern, tag in _COMPILED_PATTERNS:
        if pattern.search(code_text):
            detected_patterns.append(tag)
            risk_flags.append(f"Dangerous pattern [{tag}]")

    audit_log(
        "input.code_validated",
        "allowed",
        {
            "hash": file_hash,
            "patterns": detected_patterns,
            "risk_count": len(risk_flags),
        },
        user_id=user_id,
        ip_address=ip_address,
    )
    return ValidationResult(True, file_hash, user_namespace, "text/plain", detected_patterns, risk_flags)


# ── Helpers ───────────────────────────────────────────────────────────────────
def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _detect_mime(data: bytes) -> str:
    for magic, mime in _MAGIC.items():
        if data[:len(magic)] == magic:
            return mime
    # Heuristic: high ratio of printable chars → text/plain
    sample = data[:1024]
    printable = sum(0x20 <= b <= 0x7E or b in (0x09, 0x0A, 0x0D) for b in sample)
    if sample and printable / len(sample) > 0.85:
        return "text/plain"
    return "application/octet-stream"


def _emit(
    is_valid: bool,
    filename: str,
    user_id: str,
    ip_address: str,
    file_hash: str,
    patterns: list[str],
    flags: list[str],
    rejection_reason: Optional[str],
) -> None:
    audit_log(
        "input.validated" if is_valid else "input.rejected",
        "allowed" if is_valid else "blocked",
        {
            "filename": filename,
            "hash": file_hash,
            "patterns": patterns,
            "risk_flags": flags,
            "rejection": rejection_reason,
        },
        user_id=user_id,
        ip_address=ip_address,
    )
