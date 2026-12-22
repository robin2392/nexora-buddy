"""Read-side queries for dashboards. Always scoped to the authenticated user's id."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChecklistItem, Meeting, Request, RequestStatus, Role, User
from app.schemas.dashboard import EmployeeDashboard, EmployeeProgressRow, ProgressOut


def progress_of(items: list[ChecklistItem]) -> ProgressOut:
    total = len(items)
    done = sum(1 for i in items if i.is_done)
    return ProgressOut(done=done, total=total, percent=round(done * 100 / total) if total else 0)


def employee_dashboard(db: Session, user: User) -> EmployeeDashboard:
    items = list(db.scalars(select(ChecklistItem).where(ChecklistItem.user_id == user.id).order_by(ChecklistItem.id)))
    reqs = list(db.scalars(select(Request).where(Request.requester_id == user.id).order_by(Request.created_at.desc(), Request.id.desc())))
    now = datetime.now(timezone.utc)
    meetings = [m for m in db.scalars(select(Meeting).where(Meeting.user_id == user.id).order_by(Meeting.scheduled_for))
                if (m.scheduled_for if m.scheduled_for.tzinfo else m.scheduled_for.replace(tzinfo=timezone.utc)) >= now]
    return EmployeeDashboard(
        welcome=f"Welcome to Nexora, {user.full_name.split()[0]}!",
        progress=progress_of(items),
        checklist=items,
        pending_requests=[r for r in reqs if r.status == RequestStatus.PENDING_APPROVAL],
        resolved_requests=[r for r in reqs if r.status != RequestStatus.PENDING_APPROVAL],
        upcoming_meetings=meetings,
    )


def onboarding_overview(db: Session) -> list[EmployeeProgressRow]:
    employees = db.scalars(select(User).where(User.role == Role.EMPLOYEE).order_by(User.join_date.desc()))
    rows = []
    for e in employees:
        items = list(db.scalars(select(ChecklistItem).where(ChecklistItem.user_id == e.id)))
        rows.append(EmployeeProgressRow(
            user_id=e.id, full_name=e.full_name, department=e.department, job_title=e.job_title,
            join_date=e.join_date.isoformat(), progress=progress_of(items)))
    return rows
