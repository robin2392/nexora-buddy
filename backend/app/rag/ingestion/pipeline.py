"""Ingestion pipeline: extract -> chunk -> embed -> store. Independent of the API layer."""
import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.rag.access import acl_flags, role_principal
from app.rag.chunking.fixed import FixedSizeChunker, TextChunk
from app.rag.embeddings.service import Embedder, EmbeddingError
from app.rag.ingestion.extractors import EmptyDocumentError, IngestionError, extract_text
from app.rag.ingestion.manifest import DocumentSpec, ManifestError, load_manifest, resolve_source
from app.rag.vectorstore.chroma_repository import ChromaRepository, VectorStoreError

logger = logging.getLogger("nexora.rag.ingestion")

Status = Literal["indexed", "unchanged", "failed", "deleted"]


@dataclass
class IngestResult:
    document_id: str
    name: str
    status: Status
    chunks: int = 0
    error: str | None = None


def chunk_metadata(spec: DocumentSpec, file_type: str, chunk: TextChunk, fingerprint: str, uploaded_at: str) -> dict:
    """Metadata stored with every chunk: provenance (for citations) plus access-control flags."""
    meta: dict = {
        "document_id": spec.document_id,
        "document_name": spec.name,
        "file_type": file_type,
        "department": spec.department.value,
        "version": spec.version,
        "uploaded_at": uploaded_at,
        "chunk_index": chunk.chunk_index,
        "fingerprint": fingerprint,
        "allowed_roles": "|".join(r.value for r in spec.allowed_roles),  # informational; flags enforce access
    }
    if chunk.page_number is not None:  # Chroma cannot store None
        meta["page"] = chunk.page_number
    meta.update(acl_flags(role_principal(r.value) for r in spec.allowed_roles))
    return meta


class IngestionPipeline:
    def __init__(self, repo: ChromaRepository, embedder: Embedder, chunker: FixedSizeChunker) -> None:
        self.repo = repo
        self.embedder = embedder
        self.chunker = chunker

    def fingerprint(self, path: Path, spec: DocumentSpec) -> str:
        """Changes when the file, its access rules/version, the chunking config or the model changes."""
        h = hashlib.sha256(path.read_bytes())
        h.update(json.dumps({
            "name": spec.name, "department": spec.department.value, "roles": [r.value for r in spec.allowed_roles],
            "version": spec.version, "chunk_size": self.chunker.chunk_size,
            "chunk_overlap": self.chunker.chunk_overlap, "model": self.embedder.model_name,
        }, sort_keys=True).encode())
        return h.hexdigest()

    def ingest_document(self, spec: DocumentSpec, path: Path, force: bool = False) -> IngestResult:
        """Index one document. Safe to repeat: unchanged documents are skipped, changed ones replaced.

        On any failure the previously indexed version (if any) is left untouched.
        """
        doc_id = spec.document_id
        try:
            fp = self.fingerprint(path, spec)
            if not force and self.repo.get_fingerprint(doc_id) == fp:
                return IngestResult(doc_id, spec.name, "unchanged", self.repo.count(doc_id))

            extracted = extract_text(path)
            chunks = self.chunker.chunk_document(extracted)
            if not chunks:
                raise EmptyDocumentError(f"{path.name} produced no chunks.")
            uploaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            embeddings = self.embedder.embed_documents([c.text for c in chunks])
            self.repo.replace_document(
                doc_id,
                ids=[f"{doc_id}::{c.chunk_index}" for c in chunks],
                texts=[c.text for c in chunks],
                embeddings=embeddings,
                metadatas=[chunk_metadata(spec, extracted.file_type, c, fp, uploaded_at) for c in chunks],
            )
            logger.info("Indexed %s (%d chunks)", doc_id, len(chunks))
            return IngestResult(doc_id, spec.name, "indexed", len(chunks))
        except (IngestionError, EmbeddingError, VectorStoreError, ManifestError, OSError) as exc:
            logger.warning("Failed to ingest %s: %s", doc_id, exc)
            return IngestResult(doc_id, spec.name, "failed", error=str(exc))

    def delete_document(self, document_id: str) -> IngestResult:
        removed = self.repo.delete_document(document_id)
        return IngestResult(document_id, document_id, "deleted", removed)

    def ingest_manifest(self, documents_dir: Path, manifest_path: Path, only: str | None = None,
                        force: bool = False, prune: bool = False) -> list[IngestResult]:
        manifest = load_manifest(manifest_path)
        specs = manifest.documents
        if only is not None:
            specs = [s for s in specs if s.document_id == only]
            if not specs:
                raise ManifestError(f"No document with id '{only}' in the manifest.")
        results: list[IngestResult] = []
        for spec in specs:
            try:
                path = resolve_source(documents_dir, spec)
            except ManifestError as exc:
                results.append(IngestResult(spec.document_id, spec.name, "failed", error=str(exc)))
                continue
            results.append(self.ingest_document(spec, path, force=force))
        if prune and only is None:
            keep = {s.document_id for s in manifest.documents}
            for stored in self.repo.list_documents():
                if stored.document_id not in keep:
                    results.append(self.delete_document(stored.document_id))
        return results
