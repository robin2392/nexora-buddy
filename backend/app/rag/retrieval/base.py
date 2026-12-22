"""Retriever contract. Keyword, hybrid (RRF) and reranking retrievers can implement the same Protocol later."""
from dataclasses import dataclass
from typing import Protocol

from app.rag.access import Principal


class RetrievalInputError(ValueError):
    """The query is unusable (empty, too long)."""


@dataclass(frozen=True)
class Citation:
    """Everything a user-facing citation may show. Deliberately excludes paths and access-control data."""

    document_id: str
    document_name: str
    page: int | None
    version: str
    department: str
    chunk_index: int


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    score: float      # cosine similarity, higher is better
    distance: float   # cosine distance (1 - score)
    citation: Citation


class Retriever(Protocol):
    def retrieve(self, query: str, principal: Principal, top_k: int | None = None) -> list[RetrievedChunk]: ...
