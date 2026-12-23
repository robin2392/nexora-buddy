import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from dataclasses import asdict

from app.agents.actions.schemas import ActionActor
from app.auth.deps import get_current_user
from app.config import get_settings
from app.database.session import get_db
from app.llm.client import LLMClient, LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.models import User
from app.observability.request_context import get_request_id
from app.rag.access import AccessDeniedError, Principal
from app.rag.embeddings.service import EmbeddingError
from app.rag.factory import get_chat_service, get_llm_client
from app.rag.retrieval.base import RetrievalInputError
from app.rag.vectorstore.chroma_repository import VectorStoreError
from app.schemas.chat import (ChatRequest, ChatResponse, ChatStatus, ConversationDetail, ConversationSummary,
                              MessageOut)
from app.services import conversations
from app.services.chat import ChatInputError, ChatService

logger = logging.getLogger("nexora.api.chat")
router = APIRouter(prefix="/api/chat", tags=["chat"])

NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db),
         service: ChatService = Depends(get_chat_service)):
    principal = Principal.from_user(user)  # identity and role from the session cookie only
    conv = None
    history = []
    if body.conversation_id:
        conv = conversations.get_owned(db, user, body.conversation_id)
        if conv is None:
            raise NOT_FOUND
        history = conversations.recent_history(db, conv, get_settings().chat_history_messages)

    try:
        reply = service.answer(principal, body.message, history, ActionActor.from_user(user))
    except (ChatInputError, RetrievalInputError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except AccessDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to company documents.") from exc
    except (EmbeddingError, VectorStoreError) as exc:
        logger.error("request_id=%s retrieval unavailable: %s", get_request_id(), type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Document search is temporarily unavailable. Please try again later.") from exc
    except LLMTimeoutError as exc:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except LLMResponseError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    # Persist only after success, so a failed attempt leaves no orphan conversation or half exchange.
    if conv is None:
        conv = conversations.create(db, user, body.message)
    assistant = conversations.add_exchange(db, conv, " ".join(body.message.split()), reply)
    return ChatResponse(
        conversation_id=conv.id, message=MessageOut.model_validate(assistant), outcome=reply.outcome.value,
        prompt_version=reply.prompt_version, request_id=get_request_id(), latency_ms=reply.total_ms,
        action=asdict(reply.action) if reply.action else None)


@router.get("/status", response_model=ChatStatus)
def assistant_status(_: User = Depends(get_current_user), llm: LLMClient = Depends(get_llm_client)):
    """Whether the local model is up. Reveals nothing about its location or configuration."""
    return ChatStatus(assistant_available=llm.is_available())


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return conversations.list_for_user(db, user)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = conversations.get_owned(db, user, conversation_id)
    if conv is None:
        raise NOT_FOUND
    return ConversationDetail(id=conv.id, title=conv.title,
                              messages=[MessageOut.model_validate(m) for m in conv.messages])


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = conversations.get_owned(db, user, conversation_id)
    if conv is None:
        raise NOT_FOUND
    conversations.delete(db, conv)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
