"""Vector-based retrieval for RAG, guarded by Zero-Trust Level 5."""

import structlog

from backend.app.config import get_settings
from rag.ingestion.embedder import Embedder

# ── Zero-Trust Level 5 ────────────────────────────────────────────────────────
from zero_trust.rag_integrity import RAGIntegrityGuard

logger = structlog.get_logger()
settings = get_settings()


class VectorRetriever:
    """Retrieve relevant documents using vector similarity search.

    All query results are validated by RAGIntegrityGuard (ZT Level 5):
      - Minimum confidence threshold filtering
      - Untrusted source rejection
      - Cross-validation flags for very high similarity
      - Contradictory security guidance detection
    """

    def __init__(self):
        self.embedder = Embedder()
        self._collection = None
        self._zt_guard: RAGIntegrityGuard | None = None

    @property
    def zt_guard(self) -> RAGIntegrityGuard:
        """Lazily initialise the integrity guard."""
        if self._zt_guard is None:
            self._zt_guard = RAGIntegrityGuard(self)
        return self._zt_guard

    def _get_collection(self):
        if self._collection is None:
            import chromadb
            client = chromadb.HttpClient(
                host=settings.chroma_host,
                port=settings.chroma_port,
            )
            self._collection = client.get_or_create_collection(
                name=settings.chroma_collection,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    async def add_documents(
        self,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict] | None = None,
    ) -> None:
        """Add documents to the vector store."""
        collection = self._get_collection()
        embeddings = self.embedder.embed(documents)
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info("retriever.added", count=len(ids))

    async def query(
        self,
        query_text: str,
        n_results: int = 5,
        where: dict | None = None,
        validate: bool = True,
    ) -> list[dict]:
        """Query the vector store for relevant documents.

        Args:
            query_text: Search query string.
            n_results: Number of candidates to return.
            where: Optional ChromaDB metadata filter.
            validate: If True (default), run Zero-Trust Level 5 validation
                      and only return accepted documents.
        """
        collection = self._get_collection()
        query_embedding = self.embedder.embed_single(query_text)

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
        )

        raw_documents: list[dict] = []
        if results and results["documents"]:
            for i, doc in enumerate(results["documents"][0]):
                raw_documents.append({
                    "content": doc,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0,
                    "id": results["ids"][0][i] if results["ids"] else "",
                })

        if not validate:
            return raw_documents

        # ── ZT Level 5: validate each result ──────────────────────────────
        accepted: list[dict] = []
        for doc in raw_documents:
            vr = self.zt_guard.validate_similarity_result(
                score=doc["distance"],
                source_id=doc["id"],
                content=doc["content"],
            )
            if vr.accepted:
                accepted.append({**doc, "zt_cross_validate": vr.requires_cross_validation})
            else:
                logger.warning(
                    "retriever.zt_rejected",
                    source=doc["id"],
                    reason=vr.rejection_reason,
                )

        logger.info(
            "retriever.query_done",
            total=len(raw_documents),
            accepted=len(accepted),
        )
        return accepted


class QueryReformulator:
    """Reformulate queries for better retrieval."""

    async def reformulate(self, query: str) -> list[str]:
        """Generate multiple query variations for better recall."""
        # Simple reformulation: original + keyword extraction
        queries = [query]

        # Extract key terms
        stop_words = {"the", "a", "an", "is", "are", "was", "were", "how", "what", "why", "when"}
        words = query.lower().split()
        keywords = [w for w in words if w not in stop_words and len(w) > 2]

        if keywords:
            queries.append(" ".join(keywords))

        return queries
