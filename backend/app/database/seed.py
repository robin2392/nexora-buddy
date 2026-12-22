"""Seed fictional Nexora Technologies demo data. Safe to call repeatedly (skips if users exist)."""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.config import get_settings
from app.models import (ChecklistItem, Department, Meeting, Request, RequestStatus,
                        RequestType, Role, User)

CHECKLIST_TEMPLATE = [
    ("Sign employment contract and policy acknowledgements", "Complete the e-signature pack sent by HR.", Department.HR),
    ("Submit bank details and tax forms", "Needed for first payroll cycle.", Department.HR),
    ("Collect laptop and ID badge", "Pick up from the IT desk on Floor 2.", Department.IT),
    ("Set up email, Slack and VPN with MFA", "Follow the IT onboarding guide.", Department.IT),
    ("Complete Information Security awareness training", "Mandatory within first week.", Department.IT),
    ("Complete Code of Conduct and POSH training", "Mandatory within first two weeks.", Department.HR),
    ("Meet your manager for 30-60-90 day goals", "Agree goals for the first three months.", Department.ENGINEERING),
    ("Office tour and desk allocation", "Facilities walkthrough with Administration.", Department.ADMINISTRATION),
]


def _users(pw_hash: str) -> list[User]:
    today = date.today()
    u = lambda **kw: User(password_hash=pw_hash, is_active=True, **kw)  # noqa: E731
    return [
        u(email="priya.nair@nexora.example", full_name="Priya Nair", role=Role.EMPLOYEE,
          department=Department.ENGINEERING, job_title="Software Engineer",
          manager_name="Rahul Verma", join_date=today - timedelta(days=3)),
        u(email="arjun.mehta@nexora.example", full_name="Arjun Mehta", role=Role.EMPLOYEE,
          department=Department.ADMINISTRATION, job_title="Office Coordinator",
          manager_name="Kavita Rao", join_date=today - timedelta(days=10)),
        u(email="meera.joseph@nexora.example", full_name="Meera Joseph", role=Role.EMPLOYEE,
          department=Department.ENGINEERING, job_title="QA Engineer",
          manager_name="Rahul Verma", join_date=today - timedelta(days=60)),
        u(email="sneha.kapoor@nexora.example", full_name="Sneha Kapoor", role=Role.HR,
          department=Department.HR, job_title="HR Manager", manager_name=None,
          join_date=today - timedelta(days=900)),
        u(email="vikram.singh@nexora.example", full_name="Vikram Singh", role=Role.IT,
          department=Department.IT, job_title="IT Support Lead", manager_name=None,
          join_date=today - timedelta(days=1200)),
    ]


def seed(db: Session, password: str | None = None) -> bool:
    """Returns True if data was inserted, False if the DB was already seeded."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return False

    pw_hash = hash_password(password or get_settings().seed_password)
    users = _users(pw_hash)
    db.add_all(users)
    db.flush()
    by = {x.email.split(".")[0]: x for x in users}
    priya, arjun, meera, sneha, vikram = by["priya"], by["arjun"], by["meera"], by["sneha"], by["vikram"]

    now = datetime.now(timezone.utc)
    done_counts = {priya.id: 2, arjun.id: 5, meera.id: 8}
    for emp in (priya, arjun, meera):
        for i, (title, desc, dept) in enumerate(CHECKLIST_TEMPLATE):
            done = i < done_counts[emp.id]
            db.add(ChecklistItem(
                user_id=emp.id, title=title, description=desc, owner_department=dept,
                is_done=done, completed_at=now - timedelta(days=1) if done else None,
            ))

    def meeting_at(days: int, hour: int) -> datetime:
        return datetime.combine(date.today() + timedelta(days=days), time(hour, 0), tzinfo=timezone.utc)

    db.add_all([
        Meeting(user_id=priya.id, title="Welcome session with HR", with_person="Sneha Kapoor", scheduled_for=meeting_at(1, 10)),
        Meeting(user_id=priya.id, title="Engineering team introduction", with_person="Rahul Verma", scheduled_for=meeting_at(2, 15)),
        Meeting(user_id=arjun.id, title="Administration team introduction", with_person="Kavita Rao", scheduled_for=meeting_at(3, 11)),
    ])

    def req(user, rtype, status, role, summary, details, reason=None, by_user=None):
        db.add(Request(requester_id=user.id, type=rtype, status=status, assigned_role=role,
                       summary=summary, details=details, decision_reason=reason,
                       decided_by_id=by_user.id if by_user else None))

    req(priya, RequestType.ACCESS, RequestStatus.APPROVED, Role.IT, "Software access: GitHub",
        {"software": "GitHub", "justification": "Need repository access for my first sprint."}, by_user=vikram)
    req(priya, RequestType.ASSET, RequestStatus.PENDING_APPROVAL, Role.IT, "Asset: External monitor",
        {"asset_type": "External monitor", "justification": "Dual-screen setup for development work."})
    req(arjun, RequestType.ACCESS, RequestStatus.PENDING_APPROVAL, Role.IT, "Software access: Jira",
        {"software": "Jira", "justification": "Track facilities tickets assigned to Administration."})
    req(meera, RequestType.ASSET, RequestStatus.REJECTED, Role.IT, "Asset: Second laptop",
        {"asset_type": "Second laptop", "justification": "Want a spare laptop."},
        reason="A second laptop is not permitted under the Asset Policy; a loaner can be requested for repairs.", by_user=vikram)
    req(arjun, RequestType.MEETING, RequestStatus.PENDING_APPROVAL, Role.HR, "Intro meeting: HR benefits walkthrough",
        {"meeting_type": "HR benefits walkthrough", "preferred_date": str(date.today() + timedelta(days=5)), "time_preference": "afternoon"})

    db.commit()
    return True
