"""All ChromaDB access lives here. Nothing else in the app imports chromadb for storage."""
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

logger = logging.getLogger("nexora.rag.vectorstore")


class VectorStoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class VectorHit:
    id: str
    text: str
    metadata: dict
    distance: float  # cosine distance: 0 = identical, 1 = unrelated


@dataclass(frozen=True)
class StoredDocument:
    document_id: str
    name: str
    file_type: str
    department: str
    version: str
    uploaded_at: str
    chunk_count: int


@contextmanager
def _guard(action: str) -> Iterator[None]:
    try:
        yield
    except VectorStoreError:
        raise
    except Exception as exc:
        logger.error("Vector store error while %s: %s", action, exc)
        raise VectorStoreError(f"Vector store error while {action} ({type(exc).__name__}).") from exc


class ChromaRepository:
    def __init__(self, persist_dir: str | Path, collection_name: str, embedding_model: str) -> None:
        self._embedding_model = embedding_model
        with _guard("opening the vector store"):
            Path(persist_dir).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(persist_dir), settings=ChromaSettings(anonymized_telemetry=False)
            )
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine", "embedding_model": embedding_model},
                embedding_function=None,  # we always supply embeddings ourselves
            )
        stored = (self._collection.metadata or {}).get("embedding_model")
        if stored and stored != embedding_model:
            raise VectorStoreError(
                f"Collection '{collection_name}' was built with embedding model '{stored}' but '{embedding_model}' "
                "is configured. Re-create the index (scripts/ingest_documents.py --reset)."
            )

    # ---- writes -------------------------------------------------------------------------------
    def replace_document(self, document_id: str, ids: Sequence[str], texts: Sequence[str],
                         embeddings: Sequence[Sequence[float]], metadatas: Sequence[dict]) -> None:
        """Idempotent: removes every existing chunk of the document, then writes the new ones.

        Deliberately delete-then-write rather than upsert: Chroma's upsert MERGES metadata into existing
        chunks, so access flags removed from a document (e.g. EMPLOYEE dropped from its ACL) would survive
        on re-indexed chunks and keep the old permission alive. If the process dies between the two steps the
        document is simply absent until re-ingested, which fails safe. Embeddings are computed before this call.
        """
        if not (len(ids) == len(texts) == len(embeddings) == len(metadatas)):
            raise VectorStoreError("Mismatched chunk batch sizes.")
        with _guard("indexing a document"):
            existing = self._collection.get(where={"document_id": document_id}, include=[])["ids"]
            if existing:
                self._collection.delete(ids=existing)
            if ids:
                self._collection.add(ids=list(ids), documents=list(texts),
                                     embeddings=[list(e) for e in embeddings], metadatas=list(metadatas))

    def delete_document(self, document_id: str) -> int:
        with _guard("deleting a document"):
            existing = self._collection.get(where={"document_id": document_id}, include=[])["ids"]
            if existing:
                self._collection.delete(ids=existing)
            return len(existing)

    def reset(self) -> None:
        with _guard("resetting the index"):
            name = self._collection.name
            self._client.delete_collection(name)
            self._collection = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine", "embedding_model": self._embedding_model},
                embedding_function=None,
            )

    # ---- reads --------------------------------------------------------------------------------
    def get_fingerprint(self, document_id: str) -> str | None:
        with _guard("reading a document fingerprint"):
            res = self._collection.get(where={"document_id": document_id}, limit=1, include=["metadatas"])
        metas = res["metadatas"] or []
        return metas[0].get("fingerprint") if metas else None

    def count(self, document_id: str | None = None) -> int:
        with _guard("counting chunks"):
            if document_id is None:
                return self._collection.count()
            return len(self._collection.get(where={"document_id": document_id}, include=[])["ids"])

    def query(self, embedding: Sequence[float], n_results: int, where: dict | None = None) -> list[VectorHit]:
        with _guard("searching"):
            total = self._collection.count()
            if total == 0 or n_results <= 0:
                return []
            res = self._collection.query(
                query_embeddings=[list(embedding)], n_results=min(n_results, total), where=where,
                include=["documents", "metadatas", "distances"],
            )
        return [
            VectorHit(id=i, text=t, metadata=dict(m), distance=float(d))
            for i, t, m, d in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0])
        ]

    def list_documents(self, where: dict | None = None) -> list[StoredDocument]:
        with _guard("listing documents"):
            metas = self._collection.get(where=where, include=["metadatas"])["metadatas"] or []
        docs: dict[str, StoredDocument] = {}
        for m in metas:
            doc_id = m["document_id"]
            prev = docs.get(doc_id)
            docs[doc_id] = StoredDocument(
                document_id=doc_id, name=m["document_name"], file_type=m["file_type"],
                department=m["department"], version=m["version"], uploaded_at=m["uploaded_at"],
                chunk_count=(prev.chunk_count if prev else 0) + 1,
            )
        return sorted(docs.values(), key=lambda d: d.name.lower())
