"""Claim verification for anti-hallucination in RAG responses."""

import structlog

from rag.retrieval.retriever import VectorRetriever

logger = structlog.get_logger()


class ClaimVerifier:
    """Verifies claims against the knowledge base to prevent hallucination."""

    def __init__(self):
        self.retriever = VectorRetriever()
        self.confidence_threshold = 0.7

    async def verify_claim(self, claim: str) -> dict:
        """Verify a single claim against the knowledge base."""
        results = await self.retriever.query(claim, n_results=3)

        if not results:
            return {
                "claim": claim,
                "verified": False,
                "confidence": 0.0,
                "sources": [],
                "reason": "No relevant sources found",
            }

        # Check similarity scores
        best_match = results[0]
        # ChromaDB returns distance; lower = more similar
        similarity = 1 - best_match.get("distance", 1.0)

        verified = similarity >= self.confidence_threshold
        return {
            "claim": claim,
            "verified": verified,
            "confidence": round(similarity, 3),
            "sources": [r["metadata"].get("source", "") for r in results[:3]],
            "reason": "Supported by knowledge base" if verified else "Low confidence match",
        }

    async def verify_claims(self, claims: list[str]) -> dict:
        """Verify multiple claims and return aggregated results."""
        results = []
        for claim in claims:
            result = await self.verify_claim(claim)
            results.append(result)

        verified_count = sum(1 for r in results if r["verified"])
        return {
            "total_claims": len(claims),
            "verified_count": verified_count,
            "unverified_count": len(claims) - verified_count,
            "overall_confidence": verified_count / len(claims) if claims else 0,
            "results": results,
        }
