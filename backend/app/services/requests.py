"""The only code that creates a Request row from the chat. Fixed columns, values built by the backend; the requester
is always the authenticated user passed in by the caller."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Request, RequestStatus


def create_request(db: Session, *, requester_id: int, type: str, assigned_role: str, summary: str,
                   details: dict) -> Request:
    row = Request(requester_id=requester_id, type=type, status=RequestStatus.PENDING_APPROVAL,
                  assigned_role=assigned_role, summary=summary[:255], details=details)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def find_by_action_id(db: Session, requester_id: int, action_id: str) -> Request | None:
    """A request this user already created from the same confirmation (a double click or a retry)."""
    recent = db.scalars(select(Request).where(Request.requester_id == requester_id)
                        .order_by(Request.id.desc()).limit(200))
    return next((r for r in recent if isinstance(r.details, dict) and r.details.get("action_id") == action_id), None)


def count_pending(db: Session, requester_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Request).where(
        Request.requester_id == requester_id, Request.status == RequestStatus.PENDING_APPROVAL)) or 0
