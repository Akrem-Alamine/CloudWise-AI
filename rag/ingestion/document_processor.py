"""Document processing pipeline for RAG ingestion."""

import hashlib
from dataclasses import dataclass

import structlog

logger = structlog.get_logger()


@dataclass
class Document:
    title: str
    source: str
    content: str
    content_hash: str
    metadata: dict | None = None


@dataclass
class Chunk:
    document_id: str
    content: str
    chunk_index: int
    metadata: dict | None = None


class DocumentProcessor:
    """Processes documents for RAG ingestion."""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def process(self, title: str, content: str, source: str, metadata: dict | None = None) -> Document:
        """Process a raw document."""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        return Document(
            title=title,
            source=source,
            content=content,
            content_hash=content_hash,
            metadata=metadata or {},
        )

    def chunk(self, document: Document) -> list[Chunk]:
        """Split document into overlapping chunks."""
        text = document.content
        chunks = []
        start = 0
        chunk_index = 0

        while start < len(text):
            end = start + self.chunk_size

            # Try to break at sentence boundary
            if end < len(text):
                last_period = text[start:end].rfind(".")
                if last_period > self.chunk_size // 2:
                    end = start + last_period + 1

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(Chunk(
                    document_id=document.content_hash,
                    content=chunk_text,
                    chunk_index=chunk_index,
                    metadata={
                        "source": document.source,
                        "title": document.title,
                        **(document.metadata or {}),
                    },
                ))
                chunk_index += 1

            start = end - self.chunk_overlap
            if start <= 0 and chunk_index > 0:
                break

        return chunks
