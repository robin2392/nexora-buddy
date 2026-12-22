import logging
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.deps import get_current_user
from app.models import User
from app.rag.access import AccessDeniedError, Principal, build_where
from app.rag.embeddings.service import EmbeddingError
from app.rag.factory import get_repository, get_retriever
from app.rag.retrieval.base import RetrievalInputError, Retriever
from app.rag.vectorstore.chroma_repository import ChromaRepository, VectorStoreError
from app.schemas.retrieval import DocumentOut, SearchHit, SearchRequest, SearchResponse

logger = logging.getLogger("nexora.api.retrieval")
router = APIRouter(prefix="/api", tags=["retrieval"])


@router.post("/retrieval/search", response_model=SearchResponse)
def search(body: SearchRequest, user: User = Depends(get_current_user),
           retriever: Retriever = Depends(get_retriever)):
    principal = Principal.from_user(user)  # identity from the session cookie only
    try:
        chunks = retriever.retrieve(body.query, principal, top_k=body.top_k)
    except RetrievalInputError as exc:
        raise HTTPException(422, str(exc)) from exc
    except AccessDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to company documents.") from exc
    except (EmbeddingError, VectorStoreError) as exc:
        logger.error("Retrieval unavailable: %s", exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Document search is temporarily unavailable. Please try again later.") from exc
    return SearchResponse(
        query=body.query, count=len(chunks),
        results=[SearchHit(text=c.text, score=c.score, distance=c.distance, citation=asdict(c.citation))
                 for c in chunks],
    )


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), repo: ChromaRepository = Depends(get_repository)):
    """Only the documents the signed-in user is allowed to read."""
    try:
        docs = repo.list_documents(where=build_where(Principal.from_user(user)))
    except AccessDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to company documents.") from exc
    except VectorStoreError as exc:
        logger.error("Document list unavailable: %s", exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Document index is temporarily unavailable.") from exc
    return [DocumentOut(**asdict(d)) for d in docs]
