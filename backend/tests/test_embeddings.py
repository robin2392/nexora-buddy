import numpy as np
import pytest

from app.rag.embeddings.service import EmbeddingError, MiniLMEmbedder, cosine


def test_real_model_produces_384_dim_finite_vectors(embedder):
    vecs = embedder.embed_documents(["Employees receive 24 days of annual leave.", "VPN needs MFA."])
    assert embedder.model_name == "all-MiniLM-L6-v2" and embedder.dimension == 384
    assert len(vecs) == 2 and all(len(v) == 384 for v in vecs)
    assert np.isfinite(np.asarray(vecs)).all()


def test_semantic_similarity_orders_correctly(embedder):
    leave, vpn = embedder.embed_documents([
        "Employees receive 24 days of paid annual leave each year.",
        "VPN access requires multi-factor authentication.",
    ])
    q = embedder.embed_query("How many vacation days do I get?")
    assert cosine(leave, q) > 0.4
    assert cosine(leave, q) > cosine(vpn, q) + 0.3


def test_embeddings_are_deterministic(embedder):
    a = embedder.embed_query("laptop replacement cycle")
    b = embedder.embed_query("laptop replacement cycle")
    assert a == pytest.approx(b, abs=1e-6)


def test_batching_returns_one_vector_per_text(embedder):
    texts = [f"policy sentence number {i} about leave" for i in range(70)]  # > batch_size
    assert len(embedder.embed_documents(texts)) == 70


def test_empty_list_returns_empty(embedder):
    assert embedder.embed_documents([]) == []


@pytest.mark.parametrize("bad", ["", "   ", "\n"])
def test_blank_text_is_rejected(embedder, bad):
    with pytest.raises(EmbeddingError, match="empty"):
        embedder.embed_query(bad)


def test_model_is_loaded_lazily_and_once():
    calls = []

    def factory():
        calls.append(1)
        return lambda texts: [[0.1] * 384 for _ in texts]

    e = MiniLMEmbedder(function_factory=factory)
    assert calls == []  # not at construction
    e.embed_query("a")
    e.embed_query("b")
    assert calls == [1]


def test_initialisation_failure_is_reported_cleanly():
    def factory():
        raise OSError("download blocked: https://secret.example/path")

    e = MiniLMEmbedder(function_factory=factory)
    with pytest.raises(EmbeddingError, match="could not be initialised") as exc:
        e.embed_query("hello")
    assert "secret.example" not in str(exc.value)  # internals are not echoed to callers
    assert "check_embeddings.py" in str(exc.value)  # but the fix is


def test_runtime_failure_is_wrapped():
    def boom(_):
        raise RuntimeError("onnx exploded")

    with pytest.raises(EmbeddingError, match="Embedding failed"):
        MiniLMEmbedder(function_factory=lambda: boom).embed_query("x")


def test_wrong_dimension_is_rejected():
    e = MiniLMEmbedder(function_factory=lambda: (lambda texts: [[0.1] * 10 for _ in texts]))
    with pytest.raises(EmbeddingError, match="shape"):
        e.embed_query("x")


def test_wrong_count_is_rejected():
    e = MiniLMEmbedder(function_factory=lambda: (lambda texts: [[0.1] * 384]))
    with pytest.raises(EmbeddingError, match="shape"):
        e.embed_documents(["a", "b"])


def test_non_finite_output_is_rejected():
    e = MiniLMEmbedder(function_factory=lambda: (lambda texts: [[float("nan")] * 384 for _ in texts]))
    with pytest.raises(EmbeddingError, match="non-finite"):
        e.embed_query("x")
