"""Centralised, tamper-evident audit logger for all Zero-Trust decisions.

Every security-relevant event is written as a JSON-Lines entry with:
- ISO-8601 timestamp
- event_type (e.g. "validation.rejected", "policy.blocked")
- outcome ("allowed" | "blocked" | "modified" | "quarantined")
- agent_id / user_id / ip_address (where available)
- Full context dict
- Entry SHA-256 chain hash (each entry hashes previous hash + content)

The chain hash means tampering with historical entries is detectable.
"""

import hashlib
import json
import logging
import os
import threading
from datetime import UTC, datetime
from typing import Any, Literal

_LOG_PATH = os.getenv("ZT_AUDIT_LOG_FILE", "logs/zero_trust_audit.jsonl")
_lock = threading.Lock()
_prev_hash = "0" * 64   # Genesis hash


def _ensure_log_dir() -> None:
    os.makedirs(os.path.dirname(_LOG_PATH) if os.path.dirname(_LOG_PATH) else ".", exist_ok=True)


def _chain_hash(entry_json: str) -> str:
    """SHA-256 of previous_hash + current entry JSON."""
    global _prev_hash
    raw = _prev_hash + entry_json
    new_hash = hashlib.sha256(raw.encode()).hexdigest()
    _prev_hash = new_hash
    return new_hash


Outcome = Literal["allowed", "blocked", "modified", "quarantined", "error"]


def audit_log(
    event_type: str,
    outcome: Outcome,
    context: dict[str, Any],
    *,
    agent_id: str | None = None,
    user_id: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Write one audit entry to the JSON-Lines log (thread-safe).

    Args:
        event_type: Dotted path identifier, e.g. "validation.rejected".
        outcome: Security decision taken.
        context: Free-form dict with all relevant details.
        agent_id: Originating agent identifier, if applicable.
        user_id: Authenticated user UUID, if applicable.
        ip_address: Client IP, if applicable.
    """
    _ensure_log_dir()

    entry: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(),
        "event": event_type,
        "outcome": outcome,
        "agent_id": agent_id,
        "user_id": user_id,
        "ip": ip_address,
        "ctx": context,
    }

    entry_json = json.dumps(entry, default=str, ensure_ascii=False)

    with _lock:
        chain = _chain_hash(entry_json)
        entry["chain"] = chain
        line = json.dumps(entry, default=str, ensure_ascii=False) + "\n"
        try:
            with open(_LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            # Never crash the application because of logging
            logging.getLogger("zero_trust.audit").error(
                "Failed to write audit log entry: %s", line.strip()
            )

    # Also emit to structlog / stdlib so it appears in the main log stream
    logging.getLogger("zero_trust.audit").info(
        "[ZT] %s → %s | agent=%s user=%s",
        event_type,
        outcome,
        agent_id or "-",
        user_id or "-",
    )


def verify_chain(log_path: str | None = None) -> tuple[bool, int]:
    """Verify the chain hash integrity of an audit log file.

    Returns:
        (is_intact, entries_verified) — False means tampering detected.
    """
    path = log_path or _LOG_PATH
    if not os.path.exists(path):
        return True, 0

    prev = "0" * 64
    count = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            stored_chain = entry.pop("chain", None)
            entry_json = json.dumps(entry, default=str, ensure_ascii=False)
            expected = hashlib.sha256((prev + entry_json).encode()).hexdigest()
            if stored_chain != expected:
                return False, count
            prev = expected
            count += 1

    return True, count
