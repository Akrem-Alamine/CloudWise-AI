"""Vector-based retrieval for RAG."""

import structlog

from backend.app.config import get_settings
from rag.ingestion.embedder import Embedder

logger = structlog.get_logger()
settings = get_settings()


class VectorRetriever:
    """Retrieve relevant documents using vector similarity search."""

    def __init__(self):
        self.embedder = Embedder()
        self._collection = None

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
    ) -> list[dict]:
        """Query the vector store for relevant documents."""
        collection = self._get_collection()
        query_embedding = self.embedder.embed_single(query_text)

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
        )

        documents = []
        if results and results["documents"]:
            for i, doc in enumerate(results["documents"][0]):
                documents.append({
                    "content": doc,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0,
                    "id": results["ids"][0][i] if results["ids"] else "",
                })

        return documents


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
