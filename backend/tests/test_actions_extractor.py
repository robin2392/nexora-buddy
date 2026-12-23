"""The LangChain extractor adapter, with the chain MOCKED: message conversion and error mapping."""
from datetime import date

import httpx
import openai
import pytest

from app.agents.actions.extractor import LangChainExtractor
from app.agents.actions.schemas import ActionExtraction
from app.agents.actions.service import load_actions_config
from app.config import PROJECT_ROOT
from app.llm.client import LLMResponseError, LLMTimeoutError, LLMUnavailableError

REQ = httpx.Request("POST", "http://127.0.0.1:8081/v1/chat/completions")


class Chain:
    def __init__(self, result):
        self.result, self.seen = result, None

    def invoke(self, messages):
        self.seen = messages
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make(result):
    ex = LangChainExtractor("http://127.0.0.1:8081/v1", "m", "Today is {today_name}, {today_iso}.")
    ex._chain = Chain(result)       # skip building the real client
    return ex


def test_conversation_and_todays_date_reach_the_chain():
    ex = make(ActionExtraction(action="wfh_request", date="2026-12-28", asset_type=None, software_name=None, reason=None))
    out = ex.extract([("user", "wfh next monday"), ("assistant", "Why?"), ("user", "appointment")], date(2026, 12, 23))
    assert out.date == "2026-12-28"
    assert ex._chain.seen == [("system", "Today is Wednesday, 2026-12-23."), ("human", "wfh next monday"),
                              ("ai", "Why?"), ("human", "appointment")]


@pytest.mark.parametrize("error,expected", [
    (openai.APITimeoutError(request=REQ), LLMTimeoutError),
    (openai.APIConnectionError(request=REQ), LLMUnavailableError),
    (openai.InternalServerError("x", response=httpx.Response(503, request=REQ), body=None), LLMUnavailableError),
    (openai.BadRequestError("x", response=httpx.Response(400, request=REQ), body=None), LLMResponseError),
    (ValueError("unparseable"), LLMResponseError),
    ("not an ActionExtraction", LLMResponseError),
])
def test_failures_become_the_apps_own_llm_errors(error, expected):
    with pytest.raises(expected) as info:
        make(error).extract([("user", "x")], date(2026, 12, 23))
    assert "127.0.0.1" not in str(info.value)          # nothing about the server location leaks


def test_the_real_client_is_built_lazily_with_the_local_endpoint_and_no_tracing(monkeypatch):
    monkeypatch.delenv("LANGSMITH_TRACING", raising=False)
    ex = LangChainExtractor("http://127.0.0.1:8081/v1", "gemma-4-e4b", "x")
    assert ex._chain is None
    chain = ex._build()
    import os

    assert os.environ["LANGSMITH_TRACING"] == "false" and chain is not None


def test_action_prompt_files_load_and_are_validated(tmp_path):
    cfg = load_actions_config(PROJECT_ROOT / "config" / "prompts")
    assert "{today_iso}" in cfg.system_template and cfg.texts["questions"]["wfh_request"]["reason"]
    (tmp_path / "actions.v1.md").write_text("x", encoding="utf-8")
    (tmp_path / "actions.v1.yaml").write_text("questions: {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        load_actions_config(tmp_path)
