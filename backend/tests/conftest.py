import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database.seed import seed
from app.database.session import Base, get_db, make_engine
from app.main import create_app

PASSWORD = "TestPass@123"
EMPLOYEE = "priya.nair@nexora.example"
EMPLOYEE_2 = "arjun.mehta@nexora.example"
HR = "sneha.kapoor@nexora.example"
IT = "vikram.singh@nexora.example"


@pytest.fixture()
def db_session():
    from app import models  # noqa: F401

    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        seed(db, password=PASSWORD)
        yield db


@pytest.fixture()
def app(db_session):
    application = create_app()
    application.dependency_overrides[get_db] = lambda: db_session
    return application


@pytest.fixture()
def client(app):
    # No `with` block: skips the lifespan so the real DB is never touched.
    return TestClient(app)


# ---------------------------------------------------------------- RAG fixtures (Phase 2)
GENERAL_DOCS = {"company-handbook", "leave-policy", "work-from-home-policy", "it-policy",
                "asset-policy", "employee-onboarding-guide"}
HR_ONLY_DOCS = {"hr-policy"}
IT_ONLY_DOCS = {"it-security-runbook"}
ALL_DOCS = GENERAL_DOCS | HR_ONLY_DOCS | IT_ONLY_DOCS
ALLOWED_DOCS = {"EMPLOYEE": GENERAL_DOCS, "HR": GENERAL_DOCS | HR_ONLY_DOCS, "IT": GENERAL_DOCS | IT_ONLY_DOCS}


@pytest.fixture(scope="session")
def embedder():
    from app.rag.embeddings.service import MiniLMEmbedder

    return MiniLMEmbedder()


@pytest.fixture()
def repo(tmp_path, embedder):
    from app.rag.vectorstore.chroma_repository import ChromaRepository

    r = ChromaRepository(tmp_path / "chroma", "test_docs", embedder.model_name)
    yield r
    from tests.helpers import clear_chroma_cache

    clear_chroma_cache()


@pytest.fixture(scope="session")
def sample_kb(tmp_path_factory, embedder):
    """The real sample documents, indexed once into a throw-away Chroma store."""
    from app.config import BACKEND_ROOT
    from app.rag.chunking.fixed import FixedSizeChunker
    from app.rag.ingestion.pipeline import IngestionPipeline
    from app.rag.vectorstore.chroma_repository import ChromaRepository

    from app.config import Settings

    cfg = Settings(_env_file=None)  # the shipped defaults, independent of any local .env
    docs_dir = BACKEND_ROOT / "data" / "documents"
    repo = ChromaRepository(tmp_path_factory.mktemp("kb") / "chroma", "sample_kb", embedder.model_name)
    pipeline = IngestionPipeline(repo, embedder, FixedSizeChunker(cfg.chunk_size, cfg.chunk_overlap))
    results = pipeline.ingest_manifest(docs_dir, docs_dir / "manifest.yaml")
    assert all(r.status == "indexed" for r in results), [r for r in results if r.status != "indexed"]
    return repo


@pytest.fixture()
def retriever(sample_kb, embedder):
    from app.config import Settings
    from app.rag.retrieval.vector import VectorRetriever

    cfg = Settings(_env_file=None)
    return VectorRetriever(sample_kb, embedder, default_top_k=cfg.retrieval_top_k,
                           max_top_k=cfg.retrieval_max_top_k, similarity_threshold=cfg.similarity_threshold,
                           max_query_chars=cfg.retrieval_max_query_chars)


@pytest.fixture()
def rag_app(app, sample_kb, retriever):
    """The FastAPI app wired to the sample knowledge base. Use together with `login`."""
    from app.rag.factory import get_repository, get_retriever

    app.dependency_overrides[get_retriever] = lambda: retriever
    app.dependency_overrides[get_repository] = lambda: sample_kb
    return app


# ---------------------------------------------------------------- Chat fixtures (Phase 3, MOCKED model)
@pytest.fixture()
def prompts():
    from app.config import PROJECT_ROOT
    from app.llm.prompts import load_prompts

    return load_prompts(PROJECT_ROOT / "config" / "prompts", "v2")


@pytest.fixture()
def fake_llm():
    from tests.helpers import FakeLLM

    return FakeLLM()


def make_chat_service(retriever, llm, prompts, **overrides):
    from app.config import Settings
    from app.services.chat import ChatService

    s = Settings(_env_file=None)
    kw = dict(max_message_chars=s.chat_max_message_chars, context_chunks=s.chat_context_chunks,
              context_char_budget=s.chat_context_char_budget, prompt_char_budget=s.chat_prompt_char_budget,
              history_message_chars=s.chat_history_message_chars, max_retrieval_query_chars=s.retrieval_max_query_chars)
    kw.update(overrides)
    return ChatService(retriever, llm, prompts, **kw)


@pytest.fixture()
def chat_service(retriever, fake_llm, prompts):
    return make_chat_service(retriever, fake_llm, prompts)


@pytest.fixture()
def chat_app(rag_app, chat_service, fake_llm):
    """The FastAPI app wired to the sample knowledge base and the MOCKED model."""
    from app.rag.factory import get_chat_service, get_llm_client

    rag_app.dependency_overrides[get_chat_service] = lambda: chat_service
    rag_app.dependency_overrides[get_llm_client] = lambda: fake_llm
    return rag_app


@pytest.fixture()
def login(app):
    """login(email) -> a fresh TestClient holding that user's session cookie."""

    def _login(email: str, password: str = PASSWORD) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return c

    return _login
