"""Confirm / cancel for a request preview. These are the only endpoints that can create a request from the chat.

Identity is the session user. The body carries a signed token (issued to that same user by the preview) and the
conversation to append the result to; any other field a client sends is ignored.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.actions.service import CANCELLED, SUBMITTED, ActionError, ActionService
from app.auth.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.observability.request_context import get_request_id
from app.rag.factory import get_action_service
from app.schemas.chat import MessageOut
from app.services import conversations

logger = logging.getLogger("nexora.api.actions")
router = APIRouter(prefix="/api/actions", tags=["actions"])


class ActionBody(BaseModel):
    token: str = Field(min_length=1, max_length=4000)
    conversation_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class RequestOut(BaseModel):
    id: int
    type: str
    status: str
    summary: str
    assigned_role: str


class ConfirmResponse(BaseModel):
    request: RequestOut
    message: MessageOut | None   # None when the request had already been submitted (nothing new was added)
    already_submitted: bool


class CancelResponse(BaseModel):
    message: MessageOut


def _service(service: ActionService | None = Depends(get_action_service)) -> ActionService:
    if service is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Requests from the chat are not enabled.")
    return service


def _conversation(db: Session, user: User, conversation_id: str):
    conv = conversations.get_owned(db, user, conversation_id)
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found.")
    return conv


@router.post("/confirm", response_model=ConfirmResponse)
def confirm(body: ActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db),
            service: ActionService = Depends(_service)):
    conv = _conversation(db, user, body.conversation_id)
    try:
        row, text, already = service.confirm(db, user, body.token)
    except ActionError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    message = None if already else MessageOut.model_validate(
        conversations.add_assistant_message(db, conv, text, SUBMITTED))
    # Ids and type only: never the request's text.
    logger.info("action confirmed request_id=%s user_id=%s role=%s created=%s type=%s row=%s", get_request_id(),
                user.id, user.role, not already, row.type, row.id)
    return ConfirmResponse(request=RequestOut(id=row.id, type=row.type, status=row.status, summary=row.summary,
                                              assigned_role=row.assigned_role),
                           message=message, already_submitted=already)


@router.post("/cancel", response_model=CancelResponse)
def cancel(body: ActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db),
           service: ActionService = Depends(_service)):
    conv = _conversation(db, user, body.conversation_id)
    text = service.cancel(user, body.token)
    return CancelResponse(message=MessageOut.model_validate(
        conversations.add_assistant_message(db, conv, text, CANCELLED)))
