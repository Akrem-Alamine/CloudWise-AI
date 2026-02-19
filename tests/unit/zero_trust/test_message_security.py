"""Unit tests for Zero-Trust Level 2 — Message Security."""

import time

import pytest

from zero_trust.exceptions import (
    MessageExpiredError,
    MessageSecurityError,
    ReplayAttackError,
    SignatureError,
)
from zero_trust.message_security import (
    AgentKeyRegistry,
    AgentMessage,
    AgentNonceStore,
    generate_agent_keypair,
    sign_message,
    verify_message,
)


@pytest.fixture()
def keypair():
    return generate_agent_keypair()

@pytest.fixture()
def registry(keypair):
    priv, pub = keypair
    reg = AgentKeyRegistry()
    reg.register("test_agent", pub)
    return reg

@pytest.fixture()
def nonce_store():
    return AgentNonceStore(ttl_seconds=60)


# ── Key generation ────────────────────────────────────────────────────────────

def test_generate_keypair_returns_pem(keypair):
    priv, pub = keypair
    assert "BEGIN RSA PRIVATE KEY" in priv or "BEGIN PRIVATE KEY" in priv
    assert "BEGIN PUBLIC KEY" in pub


# ── sign_message ──────────────────────────────────────────────────────────────

def test_sign_message_produces_valid_message(keypair):
    priv, _ = keypair
    msg = sign_message("test_agent", {"result": 42}, priv)
    assert msg.agent_id == "test_agent"
    assert len(msg.nonce) == 36       # UUID4
    assert len(msg.payload_hash) == 64  # SHA-256
    assert len(msg.signature) > 0

def test_sign_message_unique_nonces(keypair):
    priv, _ = keypair
    m1 = sign_message("test_agent", {"x": 1}, priv)
    m2 = sign_message("test_agent", {"x": 1}, priv)
    assert m1.nonce != m2.nonce


# ── verify_message ────────────────────────────────────────────────────────────

def test_verify_valid_message(keypair, registry, nonce_store):
    priv, _ = keypair
    msg = sign_message("test_agent", {"data": "hello"}, priv)
    payload = verify_message(msg, registry, nonce_store)
    assert payload == {"data": "hello"}

def test_verify_replay_attack(keypair, registry, nonce_store):
    priv, _ = keypair
    msg = sign_message("test_agent", {"x": 1}, priv)
    verify_message(msg, registry, nonce_store)
    with pytest.raises(ReplayAttackError):
        verify_message(msg, registry, nonce_store)  # Second use = replay

def test_verify_expired_message(keypair, registry, nonce_store):
    priv, _ = keypair
    msg = sign_message("test_agent", {"x": 1}, priv)
    msg.timestamp = time.time() - 999  # Very old
    with pytest.raises(MessageExpiredError):
        verify_message(msg, registry, nonce_store)

def test_verify_unknown_agent(keypair, nonce_store):
    priv, _ = keypair
    registry = AgentKeyRegistry()  # Empty — agent not registered
    msg = sign_message("ghost_agent", {"x": 1}, priv)
    with pytest.raises(MessageSecurityError, match="No public key"):
        verify_message(msg, registry, nonce_store)

def test_verify_tampered_payload(keypair, registry, nonce_store):
    priv, _ = keypair
    msg = sign_message("test_agent", {"safe": True}, priv)
    msg.payload["safe"] = False  # Tamper
    with pytest.raises(MessageSecurityError, match="hash mismatch"):
        verify_message(msg, registry, nonce_store)

def test_verify_invalid_signature(keypair, registry, nonce_store):
    priv, _ = keypair
    msg = sign_message("test_agent", {"x": 1}, priv)
    msg.signature = "deadbeef" * 64  # Corrupt signature
    with pytest.raises(SignatureError):
        verify_message(msg, registry, nonce_store)


# ── Registry ──────────────────────────────────────────────────────────────────

def test_registry_freeze_prevents_new_keys():
    _, pub = generate_agent_keypair()
    reg = AgentKeyRegistry()
    reg.register("agent_a", pub)
    reg.freeze()
    with pytest.raises(RuntimeError, match="frozen"):
        reg.register("agent_b", pub)
