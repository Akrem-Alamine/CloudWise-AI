"""Unit tests for Zero-Trust Level 1 — Input Validator."""

import pytest

from zero_trust.config import ZeroTrustConfig
from zero_trust.exceptions import RateLimitError
from zero_trust.input_validator import (
    ValidationResult,
    _detect_mime,
    validate_code_text,
    validate_upload,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def zt_enabled(monkeypatch):
    """Ensure Zero-Trust is active for these tests."""
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True, rate_limit_ip_per_minute=100, rate_limit_user_per_minute=100)
    yield
    cfg_mod._config = None


# ── MIME detection ────────────────────────────────────────────────────────────

def test_detect_mime_zip():
    assert _detect_mime(b"PK\x03\x04" + b"\x00" * 100) == "application/zip"

def test_detect_mime_gzip():
    assert _detect_mime(b"\x1f\x8b" + b"\x00" * 100) == "application/gzip"

def test_detect_mime_text():
    assert _detect_mime(b"pragma solidity ^0.8.0;\n") == "text/plain"

def test_detect_mime_binary():
    result = _detect_mime(bytes(range(256)))
    assert result == "application/octet-stream"


# ── File validation ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_valid_zip_upload():
    # Minimal valid ZIP magic bytes + padding
    zip_bytes = b"PK\x03\x04" + b"\x00" * 200
    result = await validate_upload(zip_bytes, "code.zip", "user-1", "127.0.0.1")
    assert result.is_valid
    assert result.detected_mime == "application/zip"
    assert len(result.file_hash) == 64  # SHA-256 hex

@pytest.mark.asyncio
async def test_executable_rejected():
    elf_bytes = b"\x7fELF" + b"\x00" * 200
    result = await validate_upload(elf_bytes, "exploit.elf", "user-2", "127.0.0.2")
    assert not result.is_valid
    assert "executable" in result.rejection_reason.lower()

@pytest.mark.asyncio
async def test_oversized_file_rejected():
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True, max_file_size_bytes=10,
                                      rate_limit_ip_per_minute=100, rate_limit_user_per_minute=100)
    big = b"PK\x03\x04" + b"A" * 100
    result = await validate_upload(big, "big.zip", "user-3", "127.0.0.3")
    assert not result.is_valid
    assert "exceeds" in result.rejection_reason.lower()

@pytest.mark.asyncio
async def test_solidity_dangerous_patterns():
    code = b"contract Evil { function hack() { assembly { pop(1) } selfdestruct(address(0)); } }"
    result = await validate_upload(code, "evil.sol", "user-4", "127.0.0.4")
    assert result.is_valid  # Not blocked, but flagged
    assert any("assembly" in p for p in result.detected_patterns)
    assert any("selfdestruct" in p for p in result.detected_patterns)

@pytest.mark.asyncio
async def test_tx_origin_detected():
    code = b"require(tx.origin == owner);"
    result = await validate_upload(code, "auth.sol", "user-5", "127.0.0.5")
    assert "solidity.tx_origin" in result.detected_patterns

@pytest.mark.asyncio
async def test_user_namespace_is_deterministic():
    r1 = await validate_upload(b"PK\x03\x04" + b"\x00" * 50, "a.zip", "user-99", "1.1.1.1")
    r2 = await validate_upload(b"PK\x03\x04" + b"\x00" * 50, "b.zip", "user-99", "1.1.1.2")
    assert r1.user_namespace == r2.user_namespace  # Same user → same namespace

@pytest.mark.asyncio
async def test_file_hash_is_sha256():
    import hashlib
    data = b"PK\x03\x04hello"
    result = await validate_upload(data, "x.zip", "user-6", "1.2.3.4")
    assert result.file_hash == hashlib.sha256(data).hexdigest()


# ── Code text validation ──────────────────────────────────────────────────────

def test_code_text_clean():
    result = validate_code_text("def foo(): return 42", "user-7")
    assert result.is_valid
    assert result.detected_patterns == []

def test_code_text_hardcoded_secret():
    result = validate_code_text('SECRET = "my-super-secret-token"', "user-8")
    assert "generic.hardcoded_secret" in result.detected_patterns

def test_code_text_eval():
    result = validate_code_text("result = eval(user_input)", "user-9")
    assert "generic.eval" in result.detected_patterns
