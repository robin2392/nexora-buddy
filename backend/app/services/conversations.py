"""Conversation persistence. EVERY query is scoped to the owning user: there is no unscoped lookup."""
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChatMessage, Conversation, User
from app.services.chat import ChatReply, HistoryMessage


def get_owned(db: Session, user: User, conversation_id: str) -> Conversation | None:
    """None for unknown ids AND for other users' conversations, so callers cannot tell the two apart."""
    return db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id))


def list_for_user(db: Session, user: User, limit: int = 50) -> list[Conversation]:
    return list(db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                           .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc()).limit(limit)))


def recent_history(db: Session, conv: Conversation, limit: int) -> list[HistoryMessage]:
    """The last `limit` messages, oldest first. Nothing older than that is ever sent to the model."""
    rows = list(db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conv.id)
                           .order_by(ChatMessage.id.desc()).limit(limit)))
    return [HistoryMessage(role=r.role, content=r.content, outcome=r.outcome) for r in reversed(rows)]


def create(db: Session, user: User, first_message: str) -> Conversation:
    title = " ".join(first_message.split())[:60] or "New conversation"
    conv = Conversation(user_id=user.id, title=title)
    db.add(conv)
    
    db.flush()
    return conv


def add_exchange(db: Session, conv: Conversation, user_text: str, reply: ChatReply) -> ChatMessage:
    """Stores the user's message and the assistant's reply together; returns the assistant message."""
    now = datetime.now(timezone.utc)
    db.add(ChatMessage(conversation_id=conv.id, role="user", content=user_text, created_at=now))
    assistant = ChatMessage(conversation_id=conv.id, role="assistant", content=reply.text,
                            citations=[asdict(c) for c in reply.citations], outcome=reply.outcome.value, created_at=now)
    db.add(assistant)
    conv.updated_at = now
    db.commit()
    db.refresh(assistant)
    return assistant


def add_assistant_message(db: Session, conv: Conversation, text: str, outcome: str) -> ChatMessage:
    """Appends one assistant message (the result of pressing Confirm or Cancel on a request card)."""
    now = datetime.now(timezone.utc)
    msg = ChatMessage(conversation_id=conv.id, role="assistant", content=text, citations=[], outcome=outcome,
                      created_at=now)
    db.add(msg)
    conv.updated_at = now
    db.commit()
    db.refresh(msg)
    return msg


def delete(db: Session, conv: Conversation) -> None:
    db.delete(conv)
    db.commit()
