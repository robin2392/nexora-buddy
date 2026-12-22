"""Download (first run, needs internet) and verify the local embedding model.   python scripts/check_embeddings.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.rag.embeddings.service import EmbeddingError, MiniLMEmbedder, cosine  # noqa: E402


def main() -> int:
    e = MiniLMEmbedder()
    docs = ["Employees receive 24 days of paid annual leave each year.", "VPN access requires multi-factor authentication."]
    query = "How many vacation days do I get?"
    try:
        t = time.time()
        vecs = e.embed_documents(docs)
        q = e.embed_query(query)
    except EmbeddingError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"model={e.model_name} dimension={len(q)} first-call={time.time() - t:.2f}s")
    print(f"similarity to leave sentence: {cosine(vecs[0], q):.3f}")
    print(f"similarity to VPN sentence:   {cosine(vecs[1], q):.3f}")
    ok = cosine(vecs[0], q) > cosine(vecs[1], q) and len(q) == e.dimension
    print("OK" if ok else "UNEXPECTED RESULT")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
