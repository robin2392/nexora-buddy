"""When a question can't be answered, the reply names the team that owns it (IT or HR), if that is clear."""
import pytest

from app.llm.prompts import PromptError, load_prompts
from app.rag.access import Principal
from app.services.chat import Outcome
from app.services.routing import route_team
from app.config import PROJECT_ROOT
from tests.helpers import model_answer

EMP = Principal(1, "EMPLOYEE")


@pytest.fixture()
def routing(prompts):
    return prompts.routing


@pytest.mark.parametrize("question,team", [
    ("i need a mouse", "it"), ("I need a new Mouse!", "it"), ("my keyboard is broken", "it"),
    ("how do I install the VPN client", "it"), ("I forgot my password", "it"), ("need a second monitor", "it"),
    ("how many sick leaves do I get", "hr"), ("when is my salary credited", "hr"), ("what is the notice period", "hr"),
    ("can I resign by email", None),            # both an HR matter (resign) and IT word (email): ambiguous -> generic
    ("I need leave to collect my laptop", None),  # HR + IT -> generic
    ("what is the capital of France", None), ("tell me a joke", None), ("is it raining", None),
    ("which items are on the menu", None),      # "it" alone and "items" must not trigger anything
    ("I want to appear for a crash test", None),  # substrings of keywords ("pc", "app") must not match inside words
    ("", None),
])
def test_route_team(routing, question, team):
    assert route_team(question, routing) == team


def test_no_routing_file_means_no_routing():
    assert route_team("i need a mouse", {}) is None


def test_the_shipped_replies_name_the_right_contacts(prompts):
    m = prompts.messages
    for kind in ("no_evidence", "unanswerable"):
        assert "it-helpdesk@nexora.example" in m[f"{kind}_it"] and "ext 2200" in m[f"{kind}_it"]
        assert "hr@nexora.example" in m[f"{kind}_hr"] and "ext 2100" in m[f"{kind}_hr"]
        assert "IT team" in m[f"{kind}_it"] and "Human Resources" in m[f"{kind}_hr"]


# ---------------------------------------------------------------- service
def test_an_it_need_with_no_matching_documents_points_to_it(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False, intent="off_topic")  # what Gemma said
    reply = chat_service.answer(EMP, "i need a mouse")
    # (whichever way the search goes for this phrasing, the user must be pointed at IT, not at everyone)
    assert reply.outcome in (Outcome.NO_EVIDENCE, Outcome.UNANSWERABLE)
    assert "IT team" in reply.text and "Human Resources" not in reply.text


def test_a_question_the_model_cannot_answer_is_routed_by_topic(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False)
    reply = chat_service.answer(EMP, "how do I install the VPN client on my laptop")
    assert reply.outcome == Outcome.UNANSWERABLE and reply.text == chat_service.prompts.messages["unanswerable_it"]


def test_an_hr_topic_is_routed_to_hr(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False)
    reply = chat_service.answer(EMP, "how many sick leaves do I get for dental surgery abroad")
    assert reply.text == chat_service.prompts.messages["unanswerable_hr"]


def test_the_model_calling_a_work_need_off_topic_is_still_routed(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False, intent="off_topic")
    reply = chat_service.answer(EMP, "how do I install the VPN client on my laptop")
    assert reply.outcome == Outcome.UNANSWERABLE and "IT team" in reply.text


def test_a_genuinely_off_topic_question_keeps_the_off_topic_reply(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False, intent="off_topic")
    reply = chat_service.answer(EMP, "tell me about annual cricket scores in the leave of absence of players")
    # 'leave' is HR vocabulary, so this one is routed; a question with no team words is not:
    reply2 = chat_service.answer(EMP, "what do you think about the new film")
    assert reply2.outcome in (Outcome.OFF_TOPIC, Outcome.NO_EVIDENCE)
    assert "IT team" not in reply2.text and "Human Resources:" not in reply2.text


def test_a_question_with_no_clear_team_gets_the_generic_reply_naming_both(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("", [], answerable=False)
    reply = chat_service.answer(EMP, "what is the dress code for client visits")
    assert reply.text == chat_service.prompts.messages["unanswerable"]
    assert "hr@nexora.example" in reply.text and "it-helpdesk@nexora.example" in reply.text


def test_answered_questions_are_never_rewritten_by_routing(chat_service, fake_llm):
    fake_llm.responder = lambda m: model_answer("You get 24 working days of annual leave [1].", [1])
    reply = chat_service.answer(EMP, "How many days of annual leave do I get per year?")
    assert reply.outcome == Outcome.ANSWERED and "24" in reply.text


# ---------------------------------------------------------------- loading and validation
def _write(tmp_path, routing_yaml, extra_messages=""):
    base = {"no_evidence": "a", "unanswerable": "b", "off_topic": "c", "blocked": "d", "unavailable": "e",
            "timeout": "f", "greeting": "g", "how_are_you": "h", "thanks": "i", "goodbye": "j", "capabilities": "k"}
    (tmp_path / "system.v9.md").write_text("S {{CANARY}}", encoding="utf-8")
    (tmp_path / "messages.v9.yaml").write_text("\n".join(f"{k}: {v}" for k, v in base.items()) + "\n" + extra_messages,
                                               encoding="utf-8")
    if routing_yaml is not None:
        (tmp_path / "routing.v9.yaml").write_text(routing_yaml, encoding="utf-8")


def test_routing_file_is_optional(tmp_path):
    _write(tmp_path, None)
    assert load_prompts(tmp_path, "v9").routing == {}


def test_routing_needs_the_matching_canned_replies(tmp_path):
    _write(tmp_path, "it: [mouse]\n")
    with pytest.raises(PromptError, match="no_evidence_it"):
        load_prompts(tmp_path, "v9")


def test_routing_loads_when_replies_exist(tmp_path):
    _write(tmp_path, "it: [mouse, ' keyboard ']\n", "no_evidence_it: x\nunanswerable_it: y\n")
    assert load_prompts(tmp_path, "v9").routing == {"it": ["mouse", "keyboard"]}


@pytest.mark.parametrize("bad", ["finance: [x]\n", "it: mouse\n", "it: [1, 2]\n", "- a\n- b\n", "it: [mouse\n"])
def test_bad_routing_files_fail_loudly(tmp_path, bad):
    _write(tmp_path, bad, "no_evidence_it: x\nunanswerable_it: y\n")
    with pytest.raises(PromptError):
        load_prompts(tmp_path, "v9")


def test_the_shipped_v2_routing_loads_and_v1_has_none():
    d = PROJECT_ROOT / "config" / "prompts"
    assert load_prompts(d, "v2").routing["it"] and load_prompts(d, "v2").routing["hr"]
    assert load_prompts(d, "v1").routing == {}
