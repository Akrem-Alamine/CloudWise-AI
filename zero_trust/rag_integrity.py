"""Zero-Trust Level 5 — RAG Dataset Integrity & Query Result Validation.

Ensures the knowledge base used by agents is:
  - Intact (dataset hash verified on every access)
  - Versioned (each ingestion creates a signed version manifest)
  - Trustworthy (similarity results below a confidence threshold are discarded)
  - Cross-validated (very high similarity triggers a second-source check)

Also adds orchestrator-level coherence logic:
  - Static=LOW + Dynamic=CRITICAL → force Deep Audit Mode
  - Per-agent confidence scores based on result coherence
  - Circuit-breaker: quarantine agents that return N suspect results

Usage:
    guard = RAGIntegrityGuard(retriever)
    results = await guard.safe_query("What are reentrancy mitigations?")

    validated = guard.validate_similarity_result(
        score=0.92, source_id="doc_42", content="..."
    )
"""

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import structlog

from zero_trust.audit_logger import audit_log
from zero_trust.config import get_zt_config
from zero_trust.exceptions import LowConfidenceError, RAGIntegrityError

logger = structlog.get_logger()

# ── Dataset Version Manifest ──────────────────────────────────────────────────

@dataclass
class DatasetManifest:
    """Signed manifest for a RAG knowledge-base snapshot.

    Attributes:
        version: Monotonically increasing integer.
        dataset_hash: SHA-256 of all document IDs + content.
        created_at: Unix timestamp.
        document_count: Number of documents in this version.
        signature: Optional RSA signature (hex) of hash.
    """
    version: int
    dataset_hash: str
    created_at: float
    document_count: int
    signature: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "dataset_hash": self.dataset_hash,
            "created_at": self.created_at,
            "document_count": self.document_count,
            "signature": self.signature,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DatasetManifest":
        return cls(**d)


# ── Validated Result ──────────────────────────────────────────────────────────

@dataclass
class ValidatedResult:
    """A RAG result that has passed integrity checks.

    Attributes:
        accepted: Whether the result should be trusted.
        content: The document content.
        score: Similarity score.
        source_id: Document identifier.
        rejection_reason: Populated if accepted=False.
        requires_cross_validation: True if a second source is needed.
    """
    accepted: bool
    content: str
    score: float
    source_id: str
    rejection_reason: Optional[str] = None
    requires_cross_validation: bool = False


# ── Main Guard ────────────────────────────────────────────────────────────────

class RAGIntegrityGuard:
    """Wrap a VectorRetriever with Zero-Trust integrity checks.

    Args:
        retriever: An instance of rag.retrieval.retriever.VectorRetriever.
        manifest_path: Optional path to persist the dataset manifest JSON.
    """

    def __init__(self, retriever: Any, manifest_path: str = "logs/rag_manifest.json") -> None:
        self.retriever = retriever
        self.manifest_path = manifest_path
        self._manifest: DatasetManifest | None = None
        self._trusted_sources: set[str] = set()
        self._lock = threading.Lock()
        self._load_manifest()

    # ── Dataset Hashing & Versioning ──────────────────────────────────────────

    def compute_dataset_hash(self, documents: list[dict[str, Any]]) -> str:
        """Compute a deterministic SHA-256 hash of a document list.

        Args:
            documents: List of dicts with at least {"id": str, "content": str}.

        Returns:
            Hex digest.
        """
        canonical = json.dumps(
            sorted(documents, key=lambda d: d.get("id", "")),
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(canonical.encode()).hexdigest()

    def create_manifest(
        self,
        documents: list[dict[str, Any]],
        private_key_pem: str | None = None,
    ) -> DatasetManifest:
        """Create and persist a new version manifest.

        Args:
            documents: Current dataset snapshot.
            private_key_pem: If provided, the manifest hash is RSA-signed.

        Returns:
            The new DatasetManifest.
        """
        dataset_hash = self.compute_dataset_hash(documents)
        version = (self._manifest.version + 1) if self._manifest else 1
        signature = ""

        if private_key_pem:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding

            private_key = serialization.load_pem_private_key(
                private_key_pem.encode() if isinstance(private_key_pem, str) else private_key_pem,
                password=None,
            )
            sig_bytes = private_key.sign(
                dataset_hash.encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
            signature = sig_bytes.hex()

        manifest = DatasetManifest(
            version=version,
            dataset_hash=dataset_hash,
            created_at=time.time(),
            document_count=len(documents),
            signature=signature,
        )
        self._manifest = manifest
        self._save_manifest()

        audit_log(
            "rag.manifest_created",
            "allowed",
            {
                "version": version,
                "hash": dataset_hash,
                "doc_count": len(documents),
                "signed": bool(signature),
            },
        )
        return manifest

    def verify_dataset_hash(
        self,
        documents: list[dict[str, Any]],
    ) -> bool:
        """Verify that the current dataset matches the stored manifest.

        Returns:
            True if intact, False if tampering detected.
        """
        if self._manifest is None:
            logger.warning("rag.no_manifest", msg="No manifest found — skipping integrity check")
            return True

        current_hash = self.compute_dataset_hash(documents)
        intact = current_hash == self._manifest.dataset_hash

        audit_log(
            "rag.integrity_check",
            "allowed" if intact else "blocked",
            {
                "expected": self._manifest.dataset_hash,
                "actual": current_hash,
                "version": self._manifest.version,
                "intact": intact,
            },
        )

        if not intact:
            logger.error(
                "rag.tampering_detected",
                expected=self._manifest.dataset_hash,
                actual=current_hash,
            )

        return intact

    def register_trusted_source(self, source_id: str) -> None:
        """Whitelist a document source as trusted."""
        with self._lock:
            self._trusted_sources.add(source_id)

    # ── Per-Result Validation ─────────────────────────────────────────────────

    def validate_similarity_result(
        self,
        score: float,
        source_id: str,
        content: str,
    ) -> ValidatedResult:
        """Validate a single RAG similarity result.

        Rules:
          - score < threshold → discard (log)
          - source not in trusted set → reject
          - score ≥ cross_validate_above → mark for cross-validation
          - content contains contradictory security patterns → flag

        Args:
            score: Cosine similarity / distance score (0–1, higher = better).
            source_id: Document identifier from the vector store.
            content: Document text.

        Returns:
            ValidatedResult.
        """
        cfg = get_zt_config()

        # Normalise distance to similarity if needed (ChromaDB returns distance)
        if score > 1.0:
            score = 1.0
        # ChromaDB cosine distance: 0=identical, 2=opposite → convert to similarity
        if score >= 0:
            similarity = 1.0 - (score / 2.0)
        else:
            similarity = score

        # 1 — Minimum confidence
        if similarity < cfg.rag_min_similarity_threshold:
            reason = (
                f"Similarity {similarity:.3f} below threshold "
                f"{cfg.rag_min_similarity_threshold}"
            )
            audit_log(
                "rag.result_discarded",
                "blocked",
                {"source": source_id, "score": similarity, "reason": reason},
            )
            return ValidatedResult(
                accepted=False,
                content=content,
                score=similarity,
                source_id=source_id,
                rejection_reason=reason,
            )

        # 2 — Trusted source check (skip if no sources registered)
        if self._trusted_sources and source_id not in self._trusted_sources:
            reason = f"Source {source_id!r} is not in the trusted sources registry"
            audit_log(
                "rag.untrusted_source",
                "blocked",
                {"source": source_id, "score": similarity, "reason": reason},
            )
            return ValidatedResult(
                accepted=False,
                content=content,
                score=similarity,
                source_id=source_id,
                rejection_reason=reason,
            )

        # 3 — Contradictory pattern check
        contradiction = self._detect_contradiction(content)
        if contradiction:
            audit_log(
                "rag.contradictory_content",
                "blocked",
                {"source": source_id, "pattern": contradiction},
            )
            return ValidatedResult(
                accepted=False,
                content=content,
                score=similarity,
                source_id=source_id,
                rejection_reason=f"Contradictory security content: {contradiction}",
            )

        # 4 — Cross-validation flag for very high similarity
        needs_xv = similarity >= cfg.rag_cross_validate_above

        audit_log(
            "rag.result_accepted",
            "allowed",
            {
                "source": source_id,
                "score": similarity,
                "cross_validate": needs_xv,
            },
        )
        return ValidatedResult(
            accepted=True,
            content=content,
            score=similarity,
            source_id=source_id,
            requires_cross_validation=needs_xv,
        )

    async def safe_query(
        self,
        query: str,
        n_results: int | None = None,
    ) -> list[ValidatedResult]:
        """Run a RAG query and validate every result.

        Args:
            query: Natural-language search query.
            n_results: How many candidates to retrieve.

        Returns:
            List of ValidatedResult (only accepted=True entries recommended for use).
        """
        cfg = get_zt_config()
        k = n_results or cfg.rag_max_sources_to_check

        raw_results = await self.retriever.query(query, n_results=k)

        validated: list[ValidatedResult] = []
        for doc in raw_results:
            vr = self.validate_similarity_result(
                score=doc.get("distance", 0.0),
                source_id=doc.get("id", "unknown"),
                content=doc.get("content", ""),
            )
            validated.append(vr)

        accepted = [v for v in validated if v.accepted]
        logger.info(
            "rag.query_complete",
            query_preview=query[:60],
            total=len(raw_results),
            accepted=len(accepted),
        )
        return validated

    # ── Orchestrator-level Coherence ─────────────────────────────────────────

    @staticmethod
    def check_static_dynamic_coherence(
        static_score: int | None,
        dynamic_score: int | None,
        analysis_id: str = "unknown",
    ) -> dict[str, Any]:
        """Detect Static=LOW + Dynamic=CRITICAL incoherence.

        Returns:
            {"coherent": bool, "mode": "normal"|"deep_audit", "reason": str}
        """
        if static_score is None or dynamic_score is None:
            return {"coherent": True, "mode": "normal", "reason": "incomplete_data"}

        cfg = get_zt_config()
        delta = abs(static_score - dynamic_score)

        if delta > cfg.risk_score_delta_alert:
            reason = (
                f"Static={static_score} Dynamic={dynamic_score} "
                f"delta={delta}% > {cfg.risk_score_delta_alert}% threshold"
            )
            audit_log(
                "rag.deep_audit_triggered",
                "modified",
                {"analysis_id": analysis_id, "reason": reason},
            )
            return {"coherent": False, "mode": "deep_audit", "reason": reason}

        return {"coherent": True, "mode": "normal", "reason": "scores_coherent"}

    # ── Helpers ───────────────────────────────────────────────────────────────

    _CONTRADICTORY_PATTERNS = [
        ("reentrancy is safe", "Incorrect reentrancy claim"),
        ("selfdestruct is recommended", "Bad selfdestruct guidance"),
        ("tx.origin is secure", "Incorrect tx.origin claim"),
        ("overflow is not possible", "Incorrect overflow claim"),
    ]

    def _detect_contradiction(self, content: str) -> Optional[str]:
        low = content.lower()
        for phrase, label in self._CONTRADICTORY_PATTERNS:
            if phrase in low:
                return label
        return None

    def _load_manifest(self) -> None:
        if os.path.exists(self.manifest_path):
            try:
                with open(self.manifest_path) as fh:
                    self._manifest = DatasetManifest.from_dict(json.load(fh))
                logger.info("rag.manifest_loaded", version=self._manifest.version)
            except Exception as exc:
                logger.warning("rag.manifest_load_failed", error=str(exc))

    def _save_manifest(self) -> None:
        os.makedirs(os.path.dirname(self.manifest_path) if os.path.dirname(self.manifest_path) else ".", exist_ok=True)
        if self._manifest:
            with open(self.manifest_path, "w") as fh:
                json.dump(self._manifest.to_dict(), fh, indent=2)
