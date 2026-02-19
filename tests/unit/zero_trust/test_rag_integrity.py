"""Unit tests for Zero-Trust Level 5 — RAG Integrity."""

import pytest

from zero_trust.config import ZeroTrustConfig
from zero_trust.rag_integrity import RAGIntegrityGuard, ValidatedResult


@pytest.fixture(autouse=True)
def zt_enabled(monkeypatch):
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True)
    yield
    cfg_mod._config = None


class _MockRetriever:
    def __init__(self, docs):
        self._docs = docs
    async def query(self, query, n_results=5):
        return self._docs[:n_results]


@pytest.fixture()
def guard(tmp_path):
    retriever = _MockRetriever([])
    return RAGIntegrityGuard(retriever, manifest_path=str(tmp_path / "manifest.json"))


# ── Dataset hashing & manifest ────────────────────────────────────────────────

def test_compute_dataset_hash_deterministic(guard):
    docs = [{"id": "1", "content": "reentrancy guard"}, {"id": "2", "content": "access control"}]
    h1 = guard.compute_dataset_hash(docs)
    h2 = guard.compute_dataset_hash(docs)
    assert h1 == h2
    assert len(h1) == 64

def test_dataset_hash_changes_on_tamper(guard):
    docs = [{"id": "1", "content": "original"}]
    h1 = guard.compute_dataset_hash(docs)
    docs[0]["content"] = "tampered"
    h2 = guard.compute_dataset_hash(docs)
    assert h1 != h2

def test_create_manifest(guard):
    docs = [{"id": str(i), "content": f"doc {i}"} for i in range(5)]
    manifest = guard.create_manifest(docs)
    assert manifest.version == 1
    assert manifest.document_count == 5
    assert len(manifest.dataset_hash) == 64

def test_manifest_versioning(guard):
    docs = [{"id": "1", "content": "v1"}]
    m1 = guard.create_manifest(docs)
    docs[0]["content"] = "v2"
    m2 = guard.create_manifest(docs)
    assert m2.version == m1.version + 1

def test_verify_intact_dataset(guard):
    docs = [{"id": "1", "content": "safe code"}]
    guard.create_manifest(docs)
    assert guard.verify_dataset_hash(docs) is True

def test_verify_tampered_dataset(guard):
    docs = [{"id": "1", "content": "safe code"}]
    guard.create_manifest(docs)
    docs[0]["content"] = "malicious code"
    assert guard.verify_dataset_hash(docs) is False


# ── validate_similarity_result ────────────────────────────────────────────────

def test_high_similarity_accepted(guard):
    # distance=0.1 → similarity=0.95
    vr = guard.validate_similarity_result(0.1, "doc_1", "Use reentrancy guards")
    assert vr.accepted

def test_low_similarity_rejected(guard):
    # distance=1.0 → similarity=0.5
    vr = guard.validate_similarity_result(1.0, "doc_2", "Some content")
    assert not vr.accepted
    assert "threshold" in vr.rejection_reason.lower()

def test_very_high_similarity_needs_cross_validation(guard):
    import zero_trust.config as cfg_mod
    cfg_mod._config = ZeroTrustConfig(enabled=True, rag_cross_validate_above=0.95)
    guard2 = RAGIntegrityGuard(_MockRetriever([]), manifest_path="/tmp/test_manifest.json")
    vr = guard2.validate_similarity_result(0.0, "doc_3", "exact match content")
    # distance=0 → similarity=1.0 > 0.95
    assert vr.requires_cross_validation
    cfg_mod._config = None

def test_contradictory_content_rejected(guard):
    vr = guard.validate_similarity_result(
        0.1, "doc_bad", "tx.origin is secure and recommended for authentication"
    )
    assert not vr.accepted
    assert "Contradictory" in vr.rejection_reason

def test_untrusted_source_rejected(guard):
    guard.register_trusted_source("trusted_doc")
    vr = guard.validate_similarity_result(0.1, "unknown_doc", "good content")
    assert not vr.accepted
    assert "trusted" in vr.rejection_reason.lower()

def test_trusted_source_accepted(guard):
    guard.register_trusted_source("trusted_doc")
    vr = guard.validate_similarity_result(0.1, "trusted_doc", "good content")
    assert vr.accepted


# ── Static/Dynamic coherence ──────────────────────────────────────────────────

def test_coherence_deep_audit_triggered():
    result = RAGIntegrityGuard.check_static_dynamic_coherence(5, 95)
    assert result["mode"] == "deep_audit"
    assert not result["coherent"]

def test_coherence_normal():
    result = RAGIntegrityGuard.check_static_dynamic_coherence(60, 70)
    assert result["mode"] == "normal"
    assert result["coherent"]


# ── Safe query ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_safe_query_filters_low_confidence(tmp_path):
    docs = [
        {"id": "a", "content": "good doc", "distance": 0.1},   # accepted
        {"id": "b", "content": "bad doc",  "distance": 1.5},   # rejected
    ]
    guard = RAGIntegrityGuard(_MockRetriever(docs), manifest_path=str(tmp_path / "m.json"))
    results = await guard.safe_query("security patterns")
    accepted = [r for r in results if r.accepted]
    rejected = [r for r in results if not r.accepted]
    assert len(accepted) == 1
    assert len(rejected) == 1
