"""ChromaDB repository + ingestion pipeline: indexing, idempotency, update, delete, persistence, manifest."""
from pathlib import Path

import pytest
import yaml

from app.models.enums import Department, Role
from app.rag.access import flag_key
from app.rag.chunking.fixed import FixedSizeChunker
from app.rag.embeddings.service import EmbeddingError
from app.rag.ingestion.manifest import DocumentSpec, ManifestError, load_manifest, resolve_source
from app.rag.ingestion.pipeline import IngestionPipeline
from app.rag.vectorstore.chroma_repository import ChromaRepository, VectorStoreError
from tests.helpers import clear_chroma_cache, make_docx, make_pdf, make_txt

LEAVE_TEXT = ("Annual leave is twenty four days per year. " * 12 + "\n\n"
              + "Sick leave needs a medical certificate after two days. " * 12)


def spec(file="doc.txt", doc_id=None, version="1.0", roles=(Role.EMPLOYEE, Role.HR), name="Test Doc",
         dept=Department.HR):
    return DocumentSpec(file=file, name=name, department=dept, allowed_roles=list(roles),
                        version=version, document_id=doc_id)


@pytest.fixture()
def pipeline(repo, embedder):
    return IngestionPipeline(repo, embedder, FixedSizeChunker(300, 50))


def all_metadata(repo: ChromaRepository):
    return repo._collection.get(include=["metadatas"])["metadatas"]


# ---------------------------------------------------------------- indexing and metadata
def test_ingest_and_search(pipeline, repo, embedder, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    r = pipeline.ingest_document(spec(), p)
    assert r.status == "indexed" and r.chunks > 1 and repo.count() == r.chunks
    hits = repo.query(embedder.embed_query("how many days of annual leave"), n_results=3)
    assert hits and "Annual leave" in hits[0].text and hits[0].distance < 0.7


def test_every_chunk_carries_full_metadata(pipeline, repo, tmp_path):
    pipeline.ingest_document(spec(version="2.5", dept=Department.IT, roles=(Role.IT,)), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    metas = all_metadata(repo)
    assert len(metas) > 1
    for m in metas:
        assert m["document_id"] == "doc" and m["document_name"] == "Test Doc" and m["file_type"] == "txt"
        assert m["department"] == "Information Technology" and m["version"] == "2.5"
        assert m["uploaded_at"].startswith("20") and m["allowed_roles"] == "IT"
        assert m[flag_key("role:IT")] is True and flag_key("role:HR") not in m
        assert isinstance(m["chunk_index"], int) and m["fingerprint"]
        assert "page" not in m  # TXT has no pages


def test_pdf_chunks_keep_page_numbers(pipeline, repo, tmp_path):
    p = make_pdf(tmp_path / "doc.pdf", ["Page one text about leave. " * 20, "Page two text about laptops. " * 20])
    pipeline.ingest_document(spec(file="doc.pdf"), p)
    pages = {m["page"] for m in all_metadata(repo)}
    assert pages == {1, 2}


def test_docx_ingests(pipeline, repo, tmp_path):
    pipeline.ingest_document(spec(file="doc.docx"), make_docx(tmp_path / "doc.docx", ["Laptop refresh every three years."]))
    assert repo.count("doc") == 1 and all_metadata(repo)[0]["file_type"] == "docx"


def test_chunk_ids_are_stable_and_unique(pipeline, repo, tmp_path):
    pipeline.ingest_document(spec(), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    ids = repo._collection.get(include=[])["ids"]
    assert len(ids) == len(set(ids)) and all(i.startswith("doc::") for i in ids)


# ---------------------------------------------------------------- idempotency / updates / deletion
def test_reingesting_unchanged_document_creates_no_duplicates(pipeline, repo, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    first = pipeline.ingest_document(spec(), p)
    ids_before = sorted(repo._collection.get(include=[])["ids"])
    for _ in range(3):
        again = pipeline.ingest_document(spec(), p)
        assert again.status == "unchanged" and again.chunks == first.chunks
    assert repo.count() == first.chunks
    assert sorted(repo._collection.get(include=[])["ids"]) == ids_before


def test_force_reindex_still_has_no_duplicates(pipeline, repo, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    n = pipeline.ingest_document(spec(), p).chunks
    assert pipeline.ingest_document(spec(), p, force=True).status == "indexed"
    assert repo.count() == n


def test_updated_content_replaces_old_chunks(pipeline, repo, embedder, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    before = pipeline.ingest_document(spec(), p).chunks
    p.write_text("Remote work is allowed two days per week.", encoding="utf-8")
    after = pipeline.ingest_document(spec(version="1.1"), p)
    assert after.status == "indexed" and after.chunks == 1 < before
    assert repo.count() == 1, "stale chunks from the old version must be gone"
    hits = repo.query(embedder.embed_query("annual leave days"), n_results=5)
    assert all("Annual leave" not in h.text for h in hits)
    assert all_metadata(repo)[0]["version"] == "1.1"


def test_access_change_triggers_reindex(pipeline, repo, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    pipeline.ingest_document(spec(roles=(Role.EMPLOYEE, Role.HR)), p)
    r = pipeline.ingest_document(spec(roles=(Role.HR,)), p)  # same file, tightened ACL
    assert r.status == "indexed"
    for m in all_metadata(repo):
        assert m.get(flag_key("role:EMPLOYEE")) is None and m[flag_key("role:HR")] is True


def test_failed_update_keeps_previous_version(pipeline, repo, tmp_path):
    p = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    n = pipeline.ingest_document(spec(), p).chunks
    p.write_bytes(b"\x00\x01\x02binary" * 40)  # now malformed
    r = pipeline.ingest_document(spec(version="9.9"), p)
    assert r.status == "failed" and "binary" in r.error
    assert repo.count() == n and all_metadata(repo)[0]["version"] == "1.0"


def test_delete_document(pipeline, repo, embedder, tmp_path):
    pipeline.ingest_document(spec(), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    pipeline.ingest_document(spec(file="other.txt", name="Other"), make_txt(tmp_path / "other.txt", "Laptop policy text here."))
    removed = pipeline.delete_document("doc")
    assert removed.status == "deleted" and removed.chunks > 1
    assert repo.count("doc") == 0 and repo.count("other") == 1
    assert all(h.metadata["document_id"] != "doc" for h in repo.query(embedder.embed_query("annual leave"), 5))
    assert pipeline.delete_document("never-existed").chunks == 0


def test_reset_empties_the_index(pipeline, repo, tmp_path):
    pipeline.ingest_document(spec(), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    repo.reset()
    assert repo.count() == 0


def test_list_documents_aggregates_chunks(pipeline, repo, tmp_path):
    pipeline.ingest_document(spec(), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    pipeline.ingest_document(spec(file="b.txt", name="Alpha"), make_txt(tmp_path / "b.txt", "Short text."))
    docs = repo.list_documents()
    assert [d.name for d in docs] == ["Alpha", "Test Doc"]  # sorted by name
    assert docs[0].chunk_count == 1 and docs[1].chunk_count == repo.count("doc")


# ---------------------------------------------------------------- persistence / safety
def test_data_persists_across_client_restart(tmp_path, embedder):
    path = tmp_path / "persist"
    repo1 = ChromaRepository(path, "persist_coll", embedder.model_name)
    f = make_txt(tmp_path / "doc.txt", LEAVE_TEXT)
    n = IngestionPipeline(repo1, embedder, FixedSizeChunker(300, 50)).ingest_document(spec(), f).chunks
    del repo1
    clear_chroma_cache()  # force a genuinely new client reading from disk
    repo2 = ChromaRepository(path, "persist_coll", embedder.model_name)
    assert repo2.count() == n
    assert repo2.query(embedder.embed_query("sick leave certificate"), 3)
    # and ingesting again after restart is still a no-op
    again = IngestionPipeline(repo2, embedder, FixedSizeChunker(300, 50)).ingest_document(spec(), f)
    assert again.status == "unchanged"
    clear_chroma_cache()


def test_embedding_model_mismatch_is_refused(tmp_path):
    ChromaRepository(tmp_path / "c", "mismatch_coll", "model-a")
    clear_chroma_cache()
    with pytest.raises(VectorStoreError, match="embedding model"):
        ChromaRepository(tmp_path / "c", "mismatch_coll", "model-b")
    clear_chroma_cache()


def test_embedding_failure_during_ingest_is_reported_and_nothing_is_indexed(repo, tmp_path):
    class BrokenEmbedder:
        model_name = "all-MiniLM-L6-v2"
        dimension = 384

        def embed_documents(self, texts):
            raise EmbeddingError("model unavailable")

    pipe = IngestionPipeline(repo, BrokenEmbedder(), FixedSizeChunker(300, 50))
    r = pipe.ingest_document(spec(), make_txt(tmp_path / "doc.txt", LEAVE_TEXT))
    assert r.status == "failed" and "model unavailable" in r.error and repo.count() == 0


@pytest.mark.parametrize("name,payload", [("e.txt", b""), ("e.pdf", b"not a pdf" * 20), ("e.docx", b"PK junk" * 20),
                                          ("e.pptx", b"x")])
def test_bad_documents_fail_gracefully(pipeline, repo, tmp_path, name, payload):
    f = tmp_path / name
    f.write_bytes(payload)
    r = pipeline.ingest_document(spec(file=name), f)
    assert r.status == "failed" and r.error and repo.count() == 0


# ---------------------------------------------------------------- manifest + sample documents
def write_manifest(tmp_path: Path, docs: list[dict]) -> Path:
    p = tmp_path / "manifest.yaml"
    p.write_text(yaml.safe_dump({"documents": docs}), encoding="utf-8")
    return p


def entry(**kw):
    base = {"file": "a.txt", "name": "A", "department": "Human Resources", "allowed_roles": ["EMPLOYEE"], "version": "1"}
    return {**base, **kw}


def test_manifest_derives_ids_and_dedupes_roles(tmp_path):
    m = load_manifest(write_manifest(tmp_path, [entry(file="Leave Policy v2.txt", allowed_roles=["HR", "EMPLOYEE", "HR"])]))
    assert m.documents[0].document_id == "leave-policy-v2"
    assert [r.value for r in m.documents[0].allowed_roles] == ["EMPLOYEE", "HR"]


@pytest.mark.parametrize("bad", [
    entry(allowed_roles=["ADMIN"]), entry(allowed_roles=[]), entry(department="Marketing"),
    entry(version=""), entry(extra_field="x"), entry(document_id="Bad ID!"),
])
def test_manifest_rejects_invalid_entries(tmp_path, bad):
    with pytest.raises(ManifestError):
        load_manifest(write_manifest(tmp_path, [bad]))


def test_manifest_rejects_duplicates_and_missing_file(tmp_path):
    with pytest.raises(ManifestError, match="duplicate"):
        load_manifest(write_manifest(tmp_path, [entry(), entry(name="B")]))
    with pytest.raises(ManifestError, match="not found"):
        load_manifest(tmp_path / "nope.yaml")


def test_path_traversal_is_blocked(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    s = spec(file="../secret.txt")
    with pytest.raises(ManifestError, match="escapes"):
        resolve_source(docs, s)


def test_manifest_ingestion_prune_and_isolation(pipeline, repo, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    make_txt(docs / "a.txt", "Alpha policy about leave and holidays.")
    make_txt(docs / "b.txt", "Beta policy about laptops.")
    (docs / "bad.txt").write_bytes(b"")
    manifest = write_manifest(docs, [entry(), entry(file="b.txt", name="B"), entry(file="bad.txt", name="Bad"),
                                     entry(file="missing.txt", name="Missing")])
    res = {r.document_id: r for r in pipeline.ingest_manifest(docs, manifest)}
    assert res["a"].status == "indexed" and res["b"].status == "indexed"
    assert res["bad"].status == "failed" and res["missing"].status == "failed"  # one failure doesn't stop the rest
    assert repo.count() == 2

    manifest = write_manifest(docs, [entry()])  # b removed from the manifest
    results = pipeline.ingest_manifest(docs, manifest, prune=True)
    assert {(r.document_id, r.status) for r in results} == {("a", "unchanged"), ("b", "deleted")}
    assert repo.count("b") == 0 and repo.count("a") == 1


def test_only_filter(pipeline, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    make_txt(docs / "a.txt", "Alpha policy text.")
    manifest = write_manifest(docs, [entry()])
    assert [r.document_id for r in pipeline.ingest_manifest(docs, manifest, only="a")] == ["a"]
    with pytest.raises(ManifestError, match="No document"):
        pipeline.ingest_manifest(docs, manifest, only="zzz")


def test_sample_documents_cover_all_formats_and_pages(sample_kb):
    docs = {d.document_id: d for d in sample_kb.list_documents()}
    assert set(docs) == {"company-handbook", "leave-policy", "work-from-home-policy", "it-policy", "asset-policy",
                         "employee-onboarding-guide", "hr-policy", "it-security-runbook"}
    assert {d.file_type for d in docs.values()} == {"pdf", "docx", "txt"}
    pages = {m["page"] for m in all_metadata(sample_kb) if m["document_id"] == "company-handbook"}
    assert pages == {1, 2, 3, 4}
