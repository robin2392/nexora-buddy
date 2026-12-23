"""Action layer building blocks: validation rules, the LangChain tools, the signed token, the routing gate."""
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.agents.actions import token as tokens
from app.agents.actions.schemas import ActionExtraction
from app.agents.actions.service import looks_like_action
from app.agents.actions.tools import (ToolContext, build_tools, clean_text, date_conflicts_with_text, prepare_asset,
                                      prepare_software, prepare_wfh)

TODAY = date(2026, 12, 23)            # a Wednesday
OLD_HAND = date(2026, 1, 5)            # joined long ago
CTX = ToolContext(today=TODAY, join_date=OLD_HAND)


def wfh(day, reason="Home appointment", ctx=CTX):
    return prepare_wfh(day.isoformat() if isinstance(day, date) else day, reason, ctx)


# ---------------------------------------------------------------- WFH rules
def test_complete_request_is_ready_and_normalised():
    r = wfh(date(2026, 12, 28), "  Home   appointment \n")
    assert r["status"] == "ready" and r["fields"] == {"date": "2026-12-28", "reason": "Home appointment"}
    assert r["error"] is None and any("HR receives" in n for n in r["notes"])


@pytest.mark.parametrize("d,r,missing", [(None, "x reason", ["date"]), ("", "x reason", ["date"]),
                                         ("next monday", "x reason", ["date"]), (20261228, "x reason", ["date"]),
                                         ("2026-12-28", None, ["reason"]), ("2026-12-28", "  ", ["reason"]),
                                         ("2026-12-28", "ab", ["reason"])])
def test_missing_or_unusable_fields_are_asked_for(d, r, missing):
    out = prepare_wfh(d, r, CTX)
    assert out["status"] == "needs_info" and out["missing"] == missing and out["fields"] is None


def test_past_date_is_rejected_but_today_is_allowed():
    assert wfh(date(2026, 12, 22))["status"] == "invalid" and "already passed" in wfh(date(2026, 12, 22))["error"]
    assert wfh(TODAY)["status"] == "ready"


@pytest.mark.parametrize("d", [date(2026, 12, 26), date(2026, 12, 27)])
def test_weekend_is_rejected(d):
    out = wfh(d)
    assert out["status"] == "invalid" and "weekend" in out["error"]


def test_too_far_ahead_is_rejected():
    assert wfh(TODAY + timedelta(days=61))["status"] == "invalid"
    assert wfh(date(2027, 2, 19))["status"] == "ready"        # exactly 58 days ahead, a Friday


def test_first_tuesday_all_hands_day_is_blocked_but_other_tuesdays_are_not():
    assert date(2027, 1, 5).weekday() == 1                      # sanity: first Tuesday of January 2027
    out = wfh(date(2027, 1, 5))
    assert out["status"] == "invalid" and "all-hands" in out["error"]
    assert wfh(date(2027, 1, 12))["status"] == "ready"           # second Tuesday
    assert wfh(date(2027, 1, 6))["status"] == "ready"            # the Wednesday after


def test_new_joiner_cannot_work_from_home_in_the_first_30_days():
    ctx = ToolContext(today=TODAY, join_date=TODAY - timedelta(days=3))     # joined 20 Dec 2026
    out = wfh(date(2026, 12, 28), ctx=ctx)
    assert out["status"] == "invalid" and "first 30 days" in out["error"] and "19 January 2027" in out["error"]
    assert wfh(date(2027, 1, 18), ctx=ctx)["status"] == "invalid"           # day 29
    assert wfh(date(2027, 1, 19), ctx=ctx)["status"] == "ready"             # day 30: allowed


def test_unknown_join_date_never_bypasses_the_new_joiner_rule():
    out = wfh(date(2026, 12, 28), ctx=ToolContext(today=TODAY, join_date=None))
    assert out["status"] == "invalid" and "joining date" in out["error"] and out["fields"] is None


def test_anchor_day_adds_a_note_but_does_not_block():
    assert any("anchor" in n for n in wfh(date(2026, 12, 29))["notes"])      # Tuesday (not the first of the month)
    assert not any("anchor" in n for n in wfh(date(2026, 12, 28))["notes"])  # Monday


def test_overlong_reason_is_rejected():
    assert wfh(date(2026, 12, 28), "x" * 301)["status"] == "invalid"


def test_clean_text_strips_control_characters():
    assert clean_text("a\x00b\x1f  c\n", 50) == "a b c" and clean_text(5, 10) is None and clean_text("  ", 10) is None


# ---------------------------------------------------------------- cross-check of the model's date
@pytest.mark.parametrize("text,day,conflict", [
    ("I want to work from home next Monday", date(2026, 12, 28), False),
    ("I want to work from home next Monday", date(2026, 12, 29), True),     # model said a Tuesday
    ("wfh tomorrow please", date(2026, 12, 24), False),
    ("wfh tomorrow please", date(2026, 12, 30), True),
    ("wfh on 28 December", date(2026, 12, 28), False),                       # explicit date: nothing to contradict
    ("wfh on monday or tuesday", date(2026, 12, 29), False),
])
def test_model_date_is_checked_against_the_employees_words(text, day, conflict):
    assert date_conflicts_with_text(day, [text], TODAY) is conflict


# ---------------------------------------------------------------- asset and software rules
@pytest.mark.parametrize("prepare,field", [(prepare_asset, "asset_type"), (prepare_software, "software_name")])
def test_asset_and_software_need_a_name_and_a_reason(prepare, field):
    ready = prepare("  Second   monitor ", "Dual screen for development", CTX)
    assert ready["status"] == "ready" and ready["fields"] == {field: "Second monitor", "reason": "Dual screen for development"}
    assert any("Approval is not automatic" in n for n in ready["notes"]) and any("IT team" in n for n in ready["notes"])
    for name in (None, "", "  ", "x", 5):
        out = prepare(name, "a reason", CTX)
        assert out["status"] == "needs_info" and out["missing"] == [field] and out["fields"] is None
    for reason in (None, "", " ", "ab"):
        out = prepare("Jira", reason, CTX)
        assert out["status"] == "needs_info" and out["missing"] == ["reason"]
    assert prepare("x" * 81, "a reason", CTX)["status"] == "invalid"
    assert prepare("Jira", "x" * 301, CTX)["status"] == "invalid"


def test_asset_and_software_clean_control_characters_and_do_not_depend_on_dates_or_join_date():
    out = prepare_software("Ji\x00ra\n", "needs\x1f it", ToolContext(today=TODAY, join_date=None))
    assert out["status"] == "ready" and out["fields"] == {"software_name": "Ji ra", "reason": "needs it"}


# ---------------------------------------------------------------- LangChain tools
def test_langchain_tool_returns_the_same_result_and_writes_nothing():
    tool = build_tools(CTX)["wfh_request"]
    assert tool.name == "prepare_wfh_request"
    assert tool.invoke({"date": "2026-12-28", "reason": "Home appointment"})["status"] == "ready"
    assert tool.invoke({"date": "2026-12-28"})["missing"] == ["reason"]


@pytest.mark.parametrize("kind,name,args", [
    ("wfh_request", "prepare_wfh_request", {"date", "reason"}),
    ("asset_request", "prepare_asset_request", {"asset_type", "reason"}),
    ("software_access_request", "prepare_software_access_request", {"software_name", "reason"}),
])
def test_tool_arguments_have_no_identity_or_approval_field(kind, name, args):
    tool = build_tools(CTX)[kind]
    assert tool.name == name and set(tool.args_schema.model_fields) == args
    with pytest.raises(Exception):
        tool.invoke({**{a: "2026-12-28" for a in args}, "user_id": 1, "role": "HR", "status": "APPROVED"})


def test_asset_and_software_tools_validate_through_langchain():
    tools = build_tools(CTX)
    assert tools["asset_request"].invoke({"asset_type": "Laptop stand"})["missing"] == ["reason"]
    assert tools["software_access_request"].invoke({"software_name": "Jira", "reason": "Track tickets"})["status"] == "ready"


def test_extraction_schema_cannot_carry_identity_or_approval():
    assert set(ActionExtraction.model_fields) == {"action", "date", "asset_type", "software_name", "reason"}
    with pytest.raises(ValidationError):
        ActionExtraction(action="approve_everything", date=None, asset_type=None, software_name=None, reason=None)
    with pytest.raises(ValidationError):    # every field is required (nullable), so the model must answer each one
        ActionExtraction(action="none")


# ---------------------------------------------------------------- signed token
def test_token_roundtrip_and_tamper_detection():
    t = tokens.sign("secret", {"v": 1, "uid": 1, "exp": 2000, "fields": {"date": "2026-12-28"}})
    assert tokens.verify("secret", t, now=1000)["uid"] == 1
    body, mac = t.split(".")
    for bad in (f"{body}.{mac[:-2]}xx", f"{tokens._b64(b'{}')}.{mac}", "garbage", "a.b.c", "", t.replace(".", "")):
        with pytest.raises(tokens.TokenInvalid):
            tokens.verify("secret", bad, now=1000)
    with pytest.raises(tokens.TokenInvalid):
        tokens.verify("other-secret", t, now=1000)


def test_token_expires():
    t = tokens.sign("s", {"v": 1, "uid": 1, "exp": 2000})
    assert tokens.verify("s", t, now=1999)
    with pytest.raises(tokens.TokenExpired):
        tokens.verify("s", t, now=2000)


def test_token_with_edited_fields_is_rejected():
    t = tokens.sign("s", {"v": 1, "uid": 1, "exp": 2000, "fields": {"date": "2026-12-28"}})
    forged = tokens._b64(b'{"exp":2000,"fields":{"date":"2026-12-29"},"uid":1,"v":1}') + "." + t.split(".")[1]
    with pytest.raises(tokens.TokenInvalid):
        tokens.verify("s", forged, now=1000)


# ---------------------------------------------------------------- routing gate
@pytest.mark.parametrize("msg", [
    "I want to work from home next Monday.", "I need to WFH tomorrow", "Please arrange work from home for 28 December",
    "i'd like to work from home on Friday", "I would like to request work from home next week",
    "I need a mouse", "Can I get a laptop stand?", "I need a second monitor for my dual-screen setup.",
    "Please give me access to Jira, I need it to track my team's tickets.", "I need access to Figma.",
    "I would like a software licence for Photoshop", "Please arrange a new keyboard for me",
])
def test_requests_pass_the_gate(msg):
    assert looks_like_action(msg)


@pytest.mark.parametrize("msg", [
    "What is the work from home policy?", "Can I work from home on Fridays?", "How many days can I work from home?",
    "Is working from home allowed on all-hands day?", "I want to know the work from home policy",
    "Tell me about work from home", "How do I request work from home?", "hello",
    "How many days of annual leave do I get?", "work from home", "How do I request software access?",
    "What is the asset policy for laptops?", "I need to know how to get a monitor",
])
def test_questions_and_other_messages_do_not_pass_the_gate(msg):
    assert not looks_like_action(msg)


# ---------------------------------------------------------------- a date the employee never mentioned is made up
from app.agents.actions.tools import mentions_a_date  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    ("I want to work from home next Monday", True), ("wfh tomorrow", True), ("I need wfh on 28 December", True),
    ("wfh on 2026-12-28", True), ("wfh on 28/12", True), ("wfh on the 5th", True), ("wfh this Friday", True),
    ("I'll work from home next week", True), ("wfh on Dec 28", True), ("Friday", True),
    ("I need to work from home, my internet installation is happening.", False),
    ("I want to work from home because I have a home appointment", False), ("yes please", False), ("", False),
])
def test_mentions_a_date(text, expected):
    assert mentions_a_date([text]) is expected
