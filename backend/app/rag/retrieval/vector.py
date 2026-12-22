"""Dense vector retrieval with access control applied inside the query and re-checked afterwards."""
import logging

from app.rag.access import Principal, build_where, is_authorized
from app.rag.embeddings.service import Embedder
from app.rag.retrieval.base import Citation, RetrievalInputError, RetrievedChunk
from app.rag.vectorstore.chroma_repository import ChromaRepository, VectorHit

logger = logging.getLogger("nexora.rag.retrieval")


class VectorRetriever:
    def __init__(self, repo: ChromaRepository, embedder: Embedder, *, default_top_k: int = 5,
                 max_top_k: int = 10, similarity_threshold: float = 0.30, max_query_chars: int = 1000) -> None:
        self.repo = repo
        self.embedder = embedder
        self.default_top_k = default_top_k
        self.max_top_k = max_top_k
        self.similarity_threshold = similarity_threshold
        self.max_query_chars = max_query_chars

    def retrieve(self, query: str, principal: Principal, top_k: int | None = None) -> list[RetrievedChunk]:
        query = (query or "").strip()
        if not query:
            raise RetrievalInputError("Query must not be empty.")
        if len(query) > self.max_query_chars:
            raise RetrievalInputError(f"Query is too long (max {self.max_query_chars} characters).")
        k = max(1, min(top_k or self.default_top_k, self.max_top_k))

        where = build_where(principal)  # raises AccessDeniedError for unknown roles; never unfiltered
        hits = self.repo.query(self.embedder.embed_query(query), n_results=k, where=where)

        results: list[RetrievedChunk] = []
        blocked = 0
        for hit in hits:
            if not is_authorized(principal, hit.metadata):
                blocked += 1
                continue
            score = 1.0 - hit.distance
            if score < self.similarity_threshold:
                continue
            results.append(self._to_chunk(hit, score))
        results.sort(key=lambda r: r.score, reverse=True)

        # Counts only: never log chunk text or the identity of withheld documents.
        logger.info("retrieval user_id=%s role=%s query_chars=%d candidates=%d returned=%d blocked=%d",
                    principal.user_id, principal.role, len(query), len(hits), len(results), blocked)
        if blocked:
            logger.error("ACCESS FILTER BREACH: %d unauthorized chunks came back for user_id=%s", blocked,
                         principal.user_id)
        return results

    @staticmethod
    def _to_chunk(hit: VectorHit, score: float) -> RetrievedChunk:
        m = hit.metadata
        return RetrievedChunk(
            text=hit.text,
            score=round(score, 4),
            distance=round(hit.distance, 4),
            citation=Citation(
                document_id=m["document_id"], document_name=m["document_name"], page=m.get("page"),
                version=m["version"], department=m["department"], chunk_index=int(m["chunk_index"]),
            ),
        )
