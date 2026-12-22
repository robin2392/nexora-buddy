"""Local embedding service. Wraps ChromaDB's bundled ONNX all-MiniLM-L6-v2 (384 dimensions, runs on CPU).

The model files (~80 MB) are downloaded once to ~/.cache/chroma/onnx_models and then used fully offline.
"""
import logging
import math
import threading
from collections.abc import Callable, Sequence
from typing import Protocol

import numpy as np

logger = logging.getLogger("nexora.rag.embeddings")


class EmbeddingError(RuntimeError):
    """The embedding model could not be loaded or produced invalid output."""


class Embedder(Protocol):
    model_name: str
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _default_factory() -> Callable[[list[str]], list]:
    from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

    return DefaultEmbeddingFunction()


class MiniLMEmbedder:
    model_name = "all-MiniLM-L6-v2"
    dimension = 384
    batch_size = 32

    def __init__(self, function_factory: Callable[[], Callable] | None = None) -> None:
        self._factory = function_factory or _default_factory
        self._fn: Callable | None = None
        self._lock = threading.Lock()

    def _function(self) -> Callable:
        if self._fn is None:
            with self._lock:
                if self._fn is None:
                    try:
                        logger.info("Loading embedding model %s", self.model_name)
                        self._fn = self._factory()
                    except Exception as exc:
                        raise EmbeddingError(
                            f"Embedding model '{self.model_name}' could not be initialised ({type(exc).__name__}). "
                            "Run scripts/check_embeddings.py while online once to download it."
                        ) from exc
        return self._fn

    def _validate(self, vectors: object, expected: int) -> list[list[float]]:
        try:
            arr = np.asarray(vectors, dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("Embedding model returned malformed output.") from exc
        if arr.ndim != 2 or arr.shape != (expected, self.dimension):
            raise EmbeddingError(
                f"Embedding model returned shape {arr.shape}, expected ({expected}, {self.dimension})."
            )
        if not np.isfinite(arr).all():
            raise EmbeddingError("Embedding model returned non-finite values.")
        return arr.tolist()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        items = list(texts)
        if not items:
            return []
        if any(not isinstance(t, str) or not t.strip() for t in items):
            raise EmbeddingError("Cannot embed empty text.")
        fn = self._function()
        out: list[list[float]] = []
        for i in range(0, len(items), self.batch_size):
            batch = items[i:i + self.batch_size]
            try:
                raw = fn(batch)
            except Exception as exc:
                raise EmbeddingError(f"Embedding failed ({type(exc).__name__}).") from exc
            out.extend(self._validate(raw, len(batch)))
        return out

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
