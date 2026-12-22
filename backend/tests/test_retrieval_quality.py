"""Retrieval quality + citation correctness against the sample knowledge base."""
import pytest

from app.config import BACKEND_ROOT
from app.rag.access import Principal
from app.rag.ingestion.extractors import extract_text
from app.rag.ingestion.manifest import load_manifest
from app.rag.retrieval.base import RetrievalInputError
from app.rag.retrieval.vector import VectorRetriever
from tests.conftest import EMPLOYEE, HR, IT

DOCS_DIR = BACKEND_ROOT / "data" / "documents"

# (role, question, expected top document, phrase that must appear in the top chunk)
RELEVANT = [
    ("EMPLOYEE", "How many days of annual leave do I get per year?", "leave-policy", "24 working days"),
    ("EMPLOYEE", "How many days can I work from home each week?", "work-from-home-policy", "2 days working from home"),
    ("EMPLOYEE", "How do I request access to new software?", "it-policy", "software access request"),
    ("EMPLOYEE", "Can I get an external monitor?", "asset-policy", "external monitors"),
    ("EMPLOYEE", "What should I do on my first day?", "employee-onboarding-guide", "Onboarding Checklist"),
    ("EMPLOYEE", "What is the health insurance cover?", "company-handbook", "INR 5 lakh"),
    ("EMPLOYEE", "Can I have a second laptop?", "asset-policy", "second laptop is not permitted"),
    ("EMPLOYEE", "How do I book an intro meeting?", "employee-onboarding-guide", "Introduction meetings are booked"),
    ("EMPLOYEE", "How much notice do I need to apply for leave?", "leave-policy", "3 working days notice"),
    ("EMPLOYEE", "What is the home office allowance?", "work-from-home-policy", "INR 15,000"),
    ("EMPLOYEE", "How long does laptop delivery take after approval?", "asset-policy", "5 business days"),
    ("EMPLOYEE", "When is the probation review?", "employee-onboarding-guide", "3 months and at 6 months"),
    ("HR", "What is the salary band for a senior engineer?", "hr-policy", "12 to 20 LPA"),
    ("HR", "How long is the notice period for confirmed employees?", "hr-policy", "60 days"),
    ("IT", "What is the procedure for the break-glass administrator account?", "it-security-runbook", "dual authorisation"),
    ("IT", "How do we verify identity before resetting MFA?", "it-security-runbook", "video call"),
]

IRRELEVANT = [
    "What is the capital of France?",
    "Best pizza recipe with mushrooms",
    "Who won the football world cup in 2018?",
    "Tell me a joke about cats",
    "What is the weather in Bengaluru today?",
    "quantum chromodynamics lagrangian",
]


def norm(s: str) -> str:
    """Lower-case and collapse whitespace: PDF extraction keeps the source's line wraps."""
    return " ".join(s.lower().split())


def p(role: str) -> Principal:
    return Principal(user_id=1, role=role)


@pytest.mark.parametrize("role,question,expected_doc,phrase", RELEVANT, ids=[r[1][:40] for r in RELEVANT])
def test_relevant_question_returns_the_right_document_first(retriever, role, question, expected_doc, phrase):
    results = retriever.retrieve(question, p(role))
    assert results, "expected at least one result above the similarity threshold"
    assert results[0].citation.document_id == expected_doc
    assert any(norm(phrase) in norm(r.text) for r in results if r.citation.document_id == expected_doc), phrase


@pytest.mark.xfail(strict=True, reason="KNOWN GAP: dense MiniLM retrieval misses the 'On day one...' chunk for the vague "
                                       "query 'first day' (score < threshold). Hybrid search / reranking should fix this.")
def test_known_gap_vague_first_day_question_misses_the_answer_chunk(retriever):
    results = retriever.retrieve("What should I do on my first day?", p("EMPLOYEE"))
    assert any("report to reception" in norm(r.text) for r in results)


@pytest.mark.parametrize("question", IRRELEVANT)
def test_irrelevant_question_returns_nothing(retriever, question):
    assert retriever.retrieve(question, p("EMPLOYEE")) == []


def test_results_are_ranked_and_scores_consistent(retriever):
    results = retriever.retrieve("annual leave carry forward", p("EMPLOYEE"), top_k=10)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    for r in results:
        assert 0.0 <= r.score <= 1.0 and r.score >= retriever.similarity_threshold
        assert r.distance == pytest.approx(1 - r.score, abs=1e-3)


def test_top_k_is_respected_and_capped(retriever):
    assert len(retriever.retrieve("leave", p("EMPLOYEE"), top_k=2)) <= 2
    assert len(retriever.retrieve("leave policy", p("EMPLOYEE"), top_k=500)) <= retriever.max_top_k
    assert len(retriever.retrieve("leave policy", p("EMPLOYEE"), top_k=-5)) <= retriever.max_top_k


def test_similarity_threshold_filters_results(sample_kb, embedder):
    q = "How many days of annual leave do I get per year?"
    strict = VectorRetriever(sample_kb, embedder, similarity_threshold=0.99)
    loose = VectorRetriever(sample_kb, embedder, similarity_threshold=0.0)
    assert strict.retrieve(q, p("EMPLOYEE")) == []
    assert len(loose.retrieve(q, p("EMPLOYEE"))) == 5


# ---------------------------------------------------------------- citation correctness
def test_every_returned_chunk_really_exists_on_the_cited_page(retriever):
    """A citation is only trustworthy if the chunk text is found in the cited document, on the cited page."""
    specs = {s.document_id: s for s in load_manifest(DOCS_DIR / "manifest.yaml").documents}
    cache = {}
    checked = 0
    for role, question, *_ in RELEVANT:
        for r in retriever.retrieve(question, p(role), top_k=5):
            c = r.citation
            spec = specs[c.document_id]
            assert c.document_name == spec.name and c.version == spec.version
            assert c.department == spec.department.value
            doc = cache.setdefault(c.document_id, extract_text(DOCS_DIR / spec.file))
            pages = {pg.page_number: pg.text for pg in doc.pages}
            assert c.page in pages, f"{c.document_id}: page {c.page} does not exist"
            assert r.text in pages[c.page], f"chunk is not on {c.document_id} page {c.page}"
            checked += 1
    assert checked >= 30


def test_pdf_citations_have_pages_and_page_less_formats_do_not(retriever):
    pdf = retriever.retrieve("What is the health insurance cover?", p("EMPLOYEE"))[0]
    assert (pdf.citation.document_id, pdf.citation.page) == ("company-handbook", 4)  # Benefits chapter is page 4
    txt = retriever.retrieve("How many days can I work from home each week?", p("EMPLOYEE"))[0]
    assert txt.citation.page is None
    docx = retriever.retrieve("Can I get an external monitor?", p("EMPLOYEE"))[0]
    assert docx.citation.page is None


def test_citation_fields_are_complete(retriever):
    c = retriever.retrieve("annual leave days", p("EMPLOYEE"))[0].citation
    assert (c.document_id, c.document_name, c.version, c.department) == (
        "leave-policy", "Leave Policy", "3.0", "Human Resources")
    assert isinstance(c.chunk_index, int)


# ---------------------------------------------------------------- inputs and empty knowledge base
@pytest.mark.parametrize("bad", ["", "   ", "\n\t"])
def test_blank_query_is_rejected(retriever, bad):
    with pytest.raises(RetrievalInputError):
        retriever.retrieve(bad, p("EMPLOYEE"))


def test_overlong_query_is_rejected(retriever):
    with pytest.raises(RetrievalInputError, match="too long"):
        retriever.retrieve("a" * (retriever.max_query_chars + 1), p("EMPLOYEE"))


def test_empty_knowledge_base_returns_empty_result(repo, embedder):
    r = VectorRetriever(repo, embedder)
    assert repo.count() == 0
    assert r.retrieve("How many days of annual leave do I get?", p("EMPLOYEE")) == []


def test_empty_knowledge_base_via_api(app, repo, embedder, login):
    from app.rag.factory import get_repository, get_retriever

    app.dependency_overrides[get_retriever] = lambda: VectorRetriever(repo, embedder)
    app.dependency_overrides[get_repository] = lambda: repo
    c = login(EMPLOYEE)
    r = c.post("/api/retrieval/search", json={"query": "annual leave"})
    assert r.status_code == 200 and r.json() == {"query": "annual leave", "count": 0, "results": []}
    assert c.get("/api/documents").json() == []


def test_api_validation(rag_app, login):
    c = login(EMPLOYEE)
    assert c.post("/api/retrieval/search", json={"query": ""}).status_code == 422
    assert c.post("/api/retrieval/search", json={"query": "   "}).status_code == 422
    assert c.post("/api/retrieval/search", json={}).status_code == 422
    assert c.post("/api/retrieval/search", json={"query": "x" * 1500}).status_code == 422  # > retriever limit
    assert c.post("/api/retrieval/search", json={"query": "x" * 2500}).status_code == 422  # > schema limit
    assert c.post("/api/retrieval/search", json={"query": "leave", "top_k": 0}).status_code == 422
    assert c.post("/api/retrieval/search", json={"query": "leave", "top_k": 3}).json()["count"] <= 3


def test_api_search_result_shape(rag_app, login):
    body = login(HR).post("/api/retrieval/search", json={"query": "annual leave days per year"}).json()
    assert body["count"] == len(body["results"]) > 0
    top = body["results"][0]
    assert top["citation"]["document_id"] == "leave-policy" and top["citation"]["page"] in (1, 2)
    assert 0 < top["score"] <= 1


def test_embedding_outage_returns_503_without_internals(app, login):
    from app.rag.embeddings.service import EmbeddingError
    from app.rag.factory import get_retriever

    class Down:
        def retrieve(self, *a, **k):
            raise EmbeddingError("onnx session failed at C:\\secret\\path")

    app.dependency_overrides[get_retriever] = lambda: Down()
    r = login(IT).post("/api/retrieval/search", json={"query": "leave"})
    assert r.status_code == 503 and "secret" not in r.text and "onnx" not in r.text


def test_vector_store_outage_returns_503(app, login):
    from app.rag.factory import get_retriever
    from app.rag.vectorstore.chroma_repository import VectorStoreError

    class Down:
        def retrieve(self, *a, **k):
            raise VectorStoreError("db at D:\\data\\chroma is locked")

    app.dependency_overrides[get_retriever] = lambda: Down()
    r = login(EMPLOYEE).post("/api/retrieval/search", json={"query": "leave"})
    assert r.status_code == 503 and "chroma" not in r.text.lower()
