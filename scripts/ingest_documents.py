"""Index the policy documents listed in the manifest into ChromaDB.

  python scripts/ingest_documents.py                 # index new/changed documents (idempotent)
  python scripts/ingest_documents.py --force         # re-embed everything
  python scripts/ingest_documents.py --only leave-policy
  python scripts/ingest_documents.py --prune         # also delete indexed documents missing from the manifest
  python scripts/ingest_documents.py --delete leave-policy
  python scripts/ingest_documents.py --reset         # wipe the index, then ingest
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import get_settings  # noqa: E402
from app.rag.embeddings.service import EmbeddingError  # noqa: E402
from app.rag.factory import get_pipeline, get_repository  # noqa: E402
from app.rag.ingestion.manifest import ManifestError  # noqa: E402
from app.rag.vectorstore.chroma_repository import VectorStoreError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", metavar="DOCUMENT_ID")
    ap.add_argument("--prune", action="store_true")
    ap.add_argument("--delete", metavar="DOCUMENT_ID")
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    s = get_settings()
    try:
        if args.reset:
            get_repository().reset()
            print("Index reset.")
        pipeline = get_pipeline()
        if args.delete:
            r = pipeline.delete_document(args.delete)
            print(f"deleted {r.document_id}: {r.chunks} chunks removed")
            return 0
        results = pipeline.ingest_manifest(
            Path(s.documents_dir), Path(s.documents_dir) / s.manifest_file,
            only=args.only, force=args.force, prune=args.prune)
    except (ManifestError, VectorStoreError, EmbeddingError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for r in results:
        detail = f"{r.chunks} chunks" if r.status != "failed" else r.error
        print(f"{r.status:9} {r.document_id:28} {detail}")
    print(f"Total chunks in index: {get_repository().count()}  (store: {s.chroma_dir})")
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
