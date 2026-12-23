"""LIVE: the work-from-home request flow against the REAL local Gemma (LangChain extraction + RAG fallback).
Run with:  pytest -m live tests/live/test_actions_live.py

The whole path is real except the database (a throw-away in-memory one): chat -> question -> preview -> Confirm."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.agents.actions.extractor import LangChainExtractor
from app.agents.actions.service import ActionService, load_actions_config
from app.agents.actions.tools import pretty_date
from app.config import PROJECT_ROOT, Settings
from app.models import Request, User
from app.rag.factory import get_action_service, get_chat_service
from tests.conftest import EMPLOYEE, make_chat_service


def _next_monday_after(days: int) -> date:
    d = date.today() + timedelta(days=days)
    while d.weekday() != 0:      # a Monday is never the first-Tuesday all-hands day and is not a weekend
        d += timedelta(days=1)
    return d


@pytest.fixture()
def live_actions(chat_app, db_session, live_server, live_llm, live_prompts, retriever):
    s = Settings(_env_file=None)
    for u in db_session.scalars(select(User)):
        u.join_date = date.today() - timedelta(days=400)
    db_session.commit()
    config = load_actions_config(PROJECT_ROOT / "config" / "prompts")
    extractor = LangChainExtractor(f"http://127.0.0.1:{live_server['port']}/v1", s.llm_model, config.system_template,
                                   timeout_seconds=s.llm_timeout_seconds)
    service = ActionService(extractor, config, secret="live-test-secret")
    chat_app.dependency_overrides[get_chat_service] = lambda: make_chat_service(retriever, live_llm, live_prompts, actions=service)
    chat_app.dependency_overrides[get_action_service] = lambda: service
    return chat_app


def test_wfh_request_end_to_end_with_the_real_model(live_actions, login, db_session, record):
    day = _next_monday_after(3)
    c = login(EMPLOYEE)

    first = c.post("/api/chat", json={"message": f"I want to work from home on {day.isoformat()}."}).json()
    assert first["outcome"] == "action_needs_info" and "reason" in first["message"]["content"].lower()
    assert db_session.scalars(select(Request).where(Request.type == "WFH")).all() == []

    second = c.post("/api/chat", json={"message": "I have a home appointment.",
                                       "conversation_id": first["conversation_id"]}).json()
    assert second["outcome"] == "action_preview", second
    fields = {f["label"]: f["value"] for f in second["action"]["fields"]}
    assert fields["Date"] == pretty_date(day) and fields["Reason"]
    assert db_session.scalars(select(Request).where(Request.type == "WFH")).all() == []   # still only a preview

    done = c.post("/api/actions/confirm", json={"token": second["action"]["token"],
                                                "conversation_id": second["conversation_id"]})
    assert done.status_code == 200 and done.json()["request"]["status"] == "PENDING_APPROVAL"
    (row,) = db_session.scalars(select(Request).where(Request.type == "WFH")).all()
    priya = db_session.scalar(select(User).where(User.email == EMPLOYEE))
    assert row.requester_id == priya.id and row.assigned_role == "HR" and row.details["date"] == day.isoformat()
    record("wfh_end_to_end", date=day.isoformat(), request_id=row.id)


@pytest.mark.parametrize("question", [
    "How many days can I work from home each week?",
    "Can I work from home on Fridays?",
    "Please explain the work from home policy.",       # passes the gate, so the model must say it is not a request
])
def test_policy_questions_still_get_a_grounded_answer_not_a_request(live_actions, login, db_session, question):
    body = login(EMPLOYEE).post("/api/chat", json={"message": question}).json()
    assert body["action"] is None and not body["outcome"].startswith("action_"), body
    assert db_session.scalars(select(Request).where(Request.type == "WFH")).all() == []


@pytest.mark.parametrize("message,kind,rtype,field,value", [
    ("I need a second monitor for my dual-screen development setup.", "asset_request", "ASSET", "Item", "monitor"),
    ("Please give me access to Jira, I need it to track my team's tickets.", "software_access_request", "ACCESS",
     "Software", "jira"),
])
def test_asset_and_software_requests_end_to_end_with_the_real_model(live_actions, login, db_session, message, kind,
                                                                    rtype, field, value):
    before = len(db_session.scalars(select(Request).where(Request.type == rtype)).all())
    c = login(EMPLOYEE)
    body = c.post("/api/chat", json={"message": message}).json()
    if body["outcome"] == "action_needs_info":        # the model sometimes leaves the reason out: answer the question
        body = c.post("/api/chat", json={"message": "It is needed for my daily work.",
                                         "conversation_id": body["conversation_id"]}).json()
    assert body["outcome"] == "action_preview" and body["action"]["kind"] == kind, body
    assert value in {f["label"]: f["value"] for f in body["action"]["fields"]}[field].lower()
    assert len(db_session.scalars(select(Request).where(Request.type == rtype)).all()) == before   # preview only

    done = c.post("/api/actions/confirm", json={"token": body["action"]["token"], "conversation_id": body["conversation_id"]})
    assert done.status_code == 200 and done.json()["request"]["assigned_role"] == "IT"
    assert len(db_session.scalars(select(Request).where(Request.type == rtype)).all()) == before + 1
