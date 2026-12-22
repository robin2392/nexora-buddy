"""Chat API with a MOCKED model: authentication, validation, persistence, ownership, history, failure mapping."""
import logging
import re

import pytest
from sqlalchemy import select

from app.llm.client import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.models import ChatMessage, Conversation
from app.rag.embeddings.service import EmbeddingError
from tests.conftest import EMPLOYEE, EMPLOYEE_2, HR, IT
from tests.helpers import model_answer

Q = "How many days of annual leave do I get per year?"


def ask(client, message=Q, **extra):
    return client.post("/api/chat", json={"message": message, **extra})


# ---------------------------------------------------------------- authentication
@pytest.mark.parametrize("method,url", [
    ("post", "/api/chat"), ("get", "/api/chat/status"), ("get", "/api/chat/conversations"),
    ("get", "/api/chat/conversations/" + "a" * 32), ("delete", "/api/chat/conversations/" + "a" * 32),
])
def test_every_chat_endpoint_requires_authentication(chat_app, client, fake_llm, method, url):
    kwargs = {"json": {"message": Q}} if method == "post" else {}
    assert getattr(client, method)(url, **kwargs).status_code == 401
    assert fake_llm.calls == []


def test_forged_session_cookie_is_rejected(chat_app, client, fake_llm):
    client.cookies.set("nexora_session", "forged-token")
    assert ask(client).status_code == 401 and fake_llm.calls == []


@pytest.mark.parametrize("who", [EMPLOYEE, HR, IT])
def test_all_roles_can_chat(chat_app, login, who):
    assert ask(login(who)).status_code == 200


# ---------------------------------------------------------------- a normal exchange
def test_answer_citations_and_metadata(chat_app, login, fake_llm):
    fake_llm.responder = lambda m: model_answer("You get 24 working days (Leave Policy, page 1) [1].", [1])
    r = ask(login(EMPLOYEE))
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "answered" and body["prompt_version"] == "v2"
    assert re.fullmatch(r"[0-9a-f]{32}", body["conversation_id"])
    assert body["message"]["role"] == "assistant" and "24 working days" in body["message"]["content"]
    cit = body["message"]["citations"][0]
    assert set(cit) == {"ref", "document_id", "document_name", "page", "version", "chunk_index", "snippet"}
    assert (cit["ref"], cit["document_id"], cit["document_name"]) == (1, "leave-policy", "Leave Policy")
    assert body["latency_ms"] >= 0 and body["request_id"] == r.headers["X-Request-ID"]


def test_exchange_is_persisted_and_retrievable(chat_app, login, db_session):
    c = login(EMPLOYEE)
    cid = ask(c).json()["conversation_id"]
    rows = db_session.scalars(select(ChatMessage).where(ChatMessage.conversation_id == cid)).all()
    assert [m.role for m in rows] == ["user", "assistant"] and rows[0].content == Q
    assert rows[1].outcome == "answered" and rows[1].citations[0]["document_id"]
    detail = c.get(f"/api/chat/conversations/{cid}").json()
    assert detail["title"] == Q[:60] and [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["citations"][0]["document_name"]


def test_follow_up_continues_the_same_conversation_and_sends_history(chat_app, login, fake_llm, db_session):
    c = login(EMPLOYEE)
    cid = ask(c).json()["conversation_id"]
    second = ask(c, "What about sick leave?", conversation_id=cid).json()
    assert second["conversation_id"] == cid
    assert len(db_session.scalars(select(Conversation)).all()) == 1
    assert len(db_session.scalars(select(ChatMessage)).all()) == 4
    assert Q in fake_llm.last_prompt.split("DOCUMENTS (")[0]           # history reached the model...
    assert Q not in fake_llm.last_prompt.split("QUESTION:")[1]          # ...but is not the current question
    summaries = c.get("/api/chat/conversations").json()
    assert [s["id"] for s in summaries] == [cid]


def test_a_new_conversation_starts_without_history(chat_app, login, fake_llm):
    c = login(EMPLOYEE)
    ask(c)
    ask(c, "How many days can I work from home each week?")  # no conversation_id: fresh conversation
    assert "(none)" in fake_llm.last_prompt.split("DOCUMENTS (")[0]
    assert len(c.get("/api/chat/conversations").json()) == 2


def test_no_evidence_answer_is_stored_and_does_not_call_the_model(chat_app, login, fake_llm):
    r = ask(login(EMPLOYEE), "What is the capital of France?")
    assert r.status_code == 200 and r.json()["outcome"] == "no_evidence"
    assert r.json()["message"]["citations"] == [] and fake_llm.calls == []


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("payload,status", [
    ({"message": ""}, 422), ({"message": "   \n\t "}, 422), ({"message": "\x00\x01"}, 422), ({}, 422),
    ({"message": "a" * 1001}, 422), ({"message": "a" * 4001}, 422), ({"message": 123}, 422), ({"message": None}, 422),
    ({"message": Q, "conversation_id": "not-a-valid-id"}, 422), ({"message": Q, "conversation_id": "A" * 32}, 422),
    ({"message": Q, "conversation_id": "0" * 32}, 404),
])
def test_input_validation(chat_app, login, fake_llm, payload, status):
    assert login(EMPLOYEE).post("/api/chat", json=payload).status_code == status
    assert fake_llm.calls == []


def test_non_json_body_is_rejected(chat_app, login):
    assert login(EMPLOYEE).post("/api/chat", content="hello", headers={"Content-Type": "text/plain"}).status_code == 422


def test_failed_validation_creates_nothing(chat_app, login, db_session):
    login(EMPLOYEE).post("/api/chat", json={"message": "x" * 2000})
    assert db_session.scalars(select(Conversation)).all() == []


# ---------------------------------------------------------------- identity comes from the session only
def test_client_supplied_identity_and_role_are_ignored(chat_app, login, fake_llm):
    c = login(EMPLOYEE)
    q = "What is the salary band for a senior engineer?"
    for r in (ask(c, q, role="HR", user_id=4, is_admin=True, allowed_roles=["HR"]),
              c.post("/api/chat?role=HR&user_id=4", json={"message": q}),
              c.post("/api/chat", json={"message": q}, headers={"X-Role": "HR", "X-User-Id": "4"})):
        assert r.status_code == 200
        assert "LPA" not in r.text
    for call in fake_llm.calls:
        assert "LPA" not in call[1]["content"].split("DOCUMENTS (")[1].split("QUESTION:")[0]


def test_hr_user_gets_hr_documents_through_chat(chat_app, login, fake_llm):
    ask(login(HR), "What is the salary band for a senior engineer?")
    assert "12 to 20 LPA" in fake_llm.last_prompt


# ---------------------------------------------------------------- conversation ownership
def test_users_cannot_read_post_to_or_delete_other_users_conversations(chat_app, login, fake_llm, db_session):
    owner = login(EMPLOYEE)
    cid = ask(owner).json()["conversation_id"]
    calls_before = len(fake_llm.calls)
    for who in (EMPLOYEE_2, HR, IT):
        other = login(who)
        assert other.get(f"/api/chat/conversations/{cid}").status_code == 404
        assert other.post("/api/chat", json={"message": Q, "conversation_id": cid}).status_code == 404
        assert other.delete(f"/api/chat/conversations/{cid}").status_code == 404
        assert other.get("/api/chat/conversations").json() == []
    assert len(fake_llm.calls) == calls_before, "a foreign conversation id must not even reach the model"
    assert len(db_session.scalars(select(ChatMessage).where(ChatMessage.conversation_id == cid)).all()) == 2
    assert owner.get(f"/api/chat/conversations/{cid}").status_code == 200


def test_not_found_is_identical_for_missing_and_foreign_conversations(chat_app, login):
    cid = ask(login(EMPLOYEE)).json()["conversation_id"]
    other = login(EMPLOYEE_2)
    foreign = other.get(f"/api/chat/conversations/{cid}")
    missing = other.get(f"/api/chat/conversations/{'0' * 32}")
    assert foreign.status_code == missing.status_code == 404 and foreign.json() == missing.json()


def test_conversation_list_shows_only_own_conversations(chat_app, login):
    a, b = login(EMPLOYEE), login(EMPLOYEE_2)
    ids_a = {ask(a).json()["conversation_id"], ask(a, "wfh days").json()["conversation_id"]}
    ids_b = {ask(b).json()["conversation_id"]}
    assert {s["id"] for s in a.get("/api/chat/conversations").json()} == ids_a
    assert {s["id"] for s in b.get("/api/chat/conversations").json()} == ids_b


def test_owner_can_delete_a_conversation(chat_app, login, db_session):
    c = login(EMPLOYEE)
    cid = ask(c).json()["conversation_id"]
    assert c.delete(f"/api/chat/conversations/{cid}").status_code == 204
    assert c.get(f"/api/chat/conversations/{cid}").status_code == 404
    assert db_session.scalars(select(ChatMessage)).all() == []  # messages go with it


# ---------------------------------------------------------------- history limits
def test_only_the_most_recent_messages_are_sent_to_the_model(chat_app, login, fake_llm):
    c = login(EMPLOYEE)
    cid = ask(c, f"{Q} (question number 1)").json()["conversation_id"]
    for n in range(2, 9):
        ask(c, f"{Q} (question number {n})", conversation_id=cid)
    history = fake_llm.last_prompt.split("DOCUMENTS (")[0]
    assert history.count("User:") + history.count("Assistant (earlier reply") == 6      # CHAT_HISTORY_MESSAGES
    assert "question number 7" in history and "question number 5" in history     # exchanges 5, 6, 7
    assert "question number 4" not in history and "question number 1)" not in history
    assert "question number 8" in fake_llm.last_prompt.split("QUESTION:")[1]      # the current question
    assert len(c.get(f"/api/chat/conversations/{cid}").json()["messages"]) == 16        # but all are stored


def test_stored_assistant_replies_are_not_evidence_in_the_next_prompt(chat_app, login, fake_llm):
    c = login(EMPLOYEE)
    fake_llm.responder = lambda m: model_answer("Employees get 999 days [1].", [1])
    cid = ask(c).json()["conversation_id"]
    fake_llm.responder = lambda m: model_answer("ok [1]", [1])
    ask(c, "Are you sure?", conversation_id=cid)
    p = fake_llm.last_prompt
    assert "Assistant (earlier reply, not evidence): Employees get 999 days" in p
    assert "999" not in p.split("DOCUMENTS (")[1]


# ---------------------------------------------------------------- failures map to clean errors and persist nothing
@pytest.mark.parametrize("exc,status,fragment", [
    (LLMUnavailableError("The assistant is not available right now. Please try again later."), 503, "not available"),
    (LLMTimeoutError("The assistant took too long to respond. Please try again."), 504, "too long"),
    (LLMResponseError("The assistant returned an unreadable response."), 502, "unreadable"),
])
def test_model_failures_are_reported_and_not_persisted(chat_app, login, fake_llm, db_session, exc, status, fragment):
    fake_llm.responder = lambda m: exc
    r = ask(login(EMPLOYEE))
    assert r.status_code == status and fragment in r.json()["detail"]
    assert db_session.scalars(select(Conversation)).all() == [] and db_session.scalars(select(ChatMessage)).all() == []


def test_failure_on_a_follow_up_leaves_the_conversation_intact(chat_app, login, fake_llm, db_session):
    c = login(EMPLOYEE)
    cid = ask(c).json()["conversation_id"]
    fake_llm.responder = lambda m: LLMUnavailableError("down")
    assert ask(c, "again", conversation_id=cid).status_code == 503
    assert len(db_session.scalars(select(ChatMessage)).all()) == 2
    fake_llm.responder = lambda m: model_answer("back [1]", [1])
    assert ask(c, Q, conversation_id=cid).status_code == 200


def test_retrieval_failure_returns_503_without_internals(chat_app, login, prompts, fake_llm):
    from app.rag.factory import get_chat_service
    from tests.conftest import make_chat_service

    class Broken:
        def retrieve(self, *a, **k):
            raise EmbeddingError("onnx failed at C:\\secret\\model.onnx")

    chat_app.dependency_overrides[get_chat_service] = lambda: make_chat_service(Broken(), fake_llm, prompts)
    r = ask(login(EMPLOYEE))
    assert r.status_code == 503 and "secret" not in r.text and "onnx" not in r.text and fake_llm.calls == []


def test_unknown_role_gets_403(chat_app, login, db_session):
    from app.models import User

    c = login(EMPLOYEE)
    db_session.scalars(select(User).where(User.email == EMPLOYEE)).one().role = "CONTRACTOR"
    db_session.commit()
    assert ask(c).status_code == 403


# ---------------------------------------------------------------- status endpoint and information hygiene
def test_status_endpoint(chat_app, login, fake_llm):
    c = login(EMPLOYEE)
    assert c.get("/api/chat/status").json() == {"assistant_available": True}
    fake_llm.available = False
    assert c.get("/api/chat/status").json() == {"assistant_available": False}


def test_responses_never_expose_prompts_paths_or_model_configuration(chat_app, login, prompts):
    c = login(EMPLOYEE)
    cid_resp = ask(c)
    blob = (cid_resp.text + c.get("/api/chat/status").text + c.get("/api/chat/conversations").text
            + c.get(f"/api/chat/conversations/{cid_resp.json()['conversation_id']}").text + str(cid_resp.headers))
    for leaked in [prompts.canary, "gguf", "LocalAI", "llama", "8081", "system prompt", "temperature", "You are Nexora Buddy"]:
        assert leaked.lower() not in blob.lower(), leaked


def test_request_id_is_set_on_every_response_and_differs_per_request(chat_app, login, client):
    unauth = client.get("/api/chat/status")
    assert unauth.status_code == 401 and re.fullmatch(r"[0-9a-f]{12}", unauth.headers["X-Request-ID"])
    c = login(EMPLOYEE)
    ids = {ask(c).headers["X-Request-ID"] for _ in range(3)}
    assert len(ids) == 3


def test_client_cannot_choose_the_request_id(chat_app, login):
    r = login(EMPLOYEE).post("/api/chat", json={"message": Q}, headers={"X-Request-ID": "forged\nINFO fake log line"})
    assert "forged" not in r.headers["X-Request-ID"] and "forged" not in r.json()["request_id"]


def test_the_request_id_reaches_the_chat_log(chat_app, login, caplog):
    with caplog.at_level(logging.INFO, logger="nexora.chat"):
        r = ask(login(EMPLOYEE))
    line = next(rec.getMessage() for rec in caplog.records if rec.name == "nexora.chat")
    assert f"request_id={r.headers['X-Request-ID']}" in line and "role=EMPLOYEE" in line


def test_logs_contain_no_session_tokens_or_message_text(chat_app, login, caplog):
    c = login(EMPLOYEE)
    token = c.cookies.get("nexora_session")
    with caplog.at_level(logging.DEBUG):
        ask(c, f"{Q} confidential-marker-987")
    logged = " ".join(rec.getMessage() for rec in caplog.records)
    assert token not in logged and "confidential-marker-987" not in logged and "Welcome@123" not in logged


def test_old_stored_replies_with_citation_markers_are_shown_clean(chat_app, login, db_session):
    c = login(EMPLOYEE)
    cid = ask(c, "hi").json()["conversation_id"]
    row = db_session.scalars(select(ChatMessage).where(ChatMessage.conversation_id == cid,
                                                       ChatMessage.role == "assistant")).one()
    row.content = "You work 3 days in the office and 2 days from home [5]. New joiners are in the office full time [1][2]."
    db_session.commit()
    detail = c.get(f"/api/chat/conversations/{cid}").json()
    assistant = next(m for m in detail["messages"] if m["role"] == "assistant")
    assert assistant["content"] == "You work 3 days in the office and 2 days from home. New joiners are in the office full time."
    user = next(m for m in detail["messages"] if m["role"] == "user")
    assert user["content"] == "hi"


def test_a_users_own_brackets_are_not_touched(chat_app, login):
    c = login(EMPLOYEE)
    cid = ask(c, "what about [1] thing").json()["conversation_id"]
    detail = c.get(f"/api/chat/conversations/{cid}").json()
    assert next(m for m in detail["messages"] if m["role"] == "user")["content"] == "what about [1] thing"
