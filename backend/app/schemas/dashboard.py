from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ChecklistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    owner_department: str
    is_done: bool
    completed_at: datetime | None


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    status: str
    assigned_role: str
    summary: str
    details: dict
    decision_reason: str | None
    created_at: datetime
    updated_at: datetime


class MeetingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    with_person: str
    scheduled_for: datetime


class ProgressOut(BaseModel):
    done: int
    total: int
    percent: int


class EmployeeDashboard(BaseModel):
    welcome: str
    progress: ProgressOut
    checklist: list[ChecklistOut]
    pending_requests: list[RequestOut]
    resolved_requests: list[RequestOut]
    upcoming_meetings: list[MeetingOut]


class EmployeeProgressRow(BaseModel):
    user_id: int
    full_name: str
    department: str
    job_title: str
    join_date: str
    progress: ProgressOut
