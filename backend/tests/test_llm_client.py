"""LLM client against a MOCKED llama.cpp server (httpx.MockTransport). No real model is involved here."""
import json
import shutil
import subprocess

import httpx
import pytest

from app.config import PROJECT_ROOT
from app.llm.client import (LLMClient, LLMResponseError, LLMTimeoutError, LLMUnavailableError)
from app.llm.prompts import PromptError, load_prompts

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


def completion(content: str, finish="stop", **extra) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 7}, **extra}


def client_for(handler, **kw) -> LLMClient:
    return LLMClient("http://llm.invalid:8081/v1", "gemma-4-e4b", transport=httpx.MockTransport(handler), **kw)


def test_successful_chat_returns_content_and_usage():
    c = client_for(lambda req: httpx.Response(200, json=completion("Hello")))
    r = c.chat([{"role": "user", "content": "hi"}])
    assert r.content == "Hello" and (r.prompt_tokens, r.completion_tokens) == (50, 7)
    assert r.latency_ms >= 0 and r.finish_reason == "stop" and r.parsed is None


def test_request_payload_is_local_and_configurable():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        seen["headers"] = dict(req.headers)
        return httpx.Response(200, json=completion('{"ok": true}'))

    c = client_for(handler, temperature=0.1, max_tokens=321, enable_thinking=False)
    c.chat([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], json_schema=SCHEMA)
    body = seen["body"]
    assert seen["url"] == "http://llm.invalid:8081/v1/chat/completions"
    assert body["model"] == "gemma-4-e4b" and body["temperature"] == 0.1 and body["max_tokens"] == 321
    assert body["stream"] is False
    assert body["chat_template_kwargs"] == {"enable_thinking": False}  # thinking is disabled per request
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert "authorization" not in seen["headers"]  # no credentials are sent anywhere


def _sent(**kw):
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json=completion("x"))

    client_for(handler, **kw).chat([{"role": "user", "content": "u"}])
    return seen


def test_hidden_thinking_is_hard_capped_at_zero_tokens_by_default():
    # Without this, Gemma 4 can start "Thinking Process: ..." and spend the whole budget with no answer.
    assert _sent()["reasoning_budget_tokens"] == 0


def test_the_reasoning_budget_is_configurable_and_can_be_left_out():
    assert _sent(reasoning_budget=64)["reasoning_budget_tokens"] == 64
    assert "reasoning_budget_tokens" not in _sent(reasoning_budget=None)


def test_no_reasoning_cap_is_sent_when_thinking_is_deliberately_enabled():
    body = _sent(enable_thinking=True)
    assert body["chat_template_kwargs"] == {"enable_thinking": True} and "reasoning_budget_tokens" not in body


def test_an_answer_lost_to_hidden_reasoning_is_reported_not_returned():
    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "",
                                                                  "reasoning_content": "Thinking Process: ..."},
                                                      "finish_reason": "length"}], "usage": {}})
    with pytest.raises(LLMResponseError):
        client_for(handler).chat([{"role": "user", "content": "u"}])


def test_per_call_overrides():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json=completion("x"))

    client_for(handler).chat([{"role": "user", "content": "u"}], temperature=0.9, max_tokens=5)
    assert seen["temperature"] == 0.9 and seen["max_tokens"] == 5


def test_structured_output_is_parsed():
    c = client_for(lambda req: httpx.Response(200, json=completion('{"ok": true}')))
    assert c.chat([{"role": "user", "content": "u"}], json_schema=SCHEMA).parsed == {"ok": True}


@pytest.mark.parametrize("content", ["not json at all", '{"ok": tru', "[1, 2]", '"just a string"'])
def test_invalid_structured_output_is_rejected(content):
    c = client_for(lambda req: httpx.Response(200, json=completion(content)))
    with pytest.raises(LLMResponseError, match="unreadable"):
        c.chat([{"role": "user", "content": "u"}], json_schema=SCHEMA)


def test_empty_content_is_an_error_not_an_empty_answer():
    """Gemma 4 with thinking enabled can burn the whole budget in reasoning_content and leave content empty."""
    body = {"choices": [{"message": {"content": "", "reasoning_content": "thinking..."}, "finish_reason": "length"}]}
    with pytest.raises(LLMResponseError, match="did not produce an answer"):
        client_for(lambda req: httpx.Response(200, json=body)).chat([{"role": "user", "content": "u"}])


def test_timeout_is_reported():
    def handler(req):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMTimeoutError, match="too long"):
        client_for(handler).chat([{"role": "user", "content": "u"}])


@pytest.mark.parametrize("exc", [httpx.ConnectError("refused"), httpx.ReadError("reset"), httpx.RemoteProtocolError("bad")])
def test_server_down_is_reported(exc):
    def handler(req):
        raise exc

    with pytest.raises(LLMUnavailableError, match="not available"):
        client_for(handler).chat([{"role": "user", "content": "u"}])


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_mean_unavailable(status):
    c = client_for(lambda req: httpx.Response(status, json={"error": {"message": "Loading model"}}))
    with pytest.raises(LLMUnavailableError):
        c.chat([{"role": "user", "content": "u"}])


def test_client_errors_become_response_errors():
    c = client_for(lambda req: httpx.Response(400, json={"error": {"message": "exceeds context size at C:\\models\\x.gguf"}}))
    with pytest.raises(LLMResponseError) as exc:
        c.chat([{"role": "user", "content": "u"}])
    assert "gguf" not in str(exc.value) and "C:" not in str(exc.value)


@pytest.mark.parametrize("body", [{}, {"choices": []}, {"choices": [{}]}, {"choices": [{"message": None}]}, ["x"]])
def test_malformed_bodies_are_rejected(body):
    with pytest.raises(LLMResponseError, match="unreadable"):
        client_for(lambda req: httpx.Response(200, json=body)).chat([{"role": "user", "content": "u"}])


def test_non_json_body_is_rejected():
    with pytest.raises(LLMResponseError):
        client_for(lambda req: httpx.Response(200, content=b"<html>proxy error</html>")).chat([{"role": "user", "content": "u"}])


def test_errors_never_leak_url_or_paths():
    def handler(req):
        raise httpx.ConnectError("could not connect to http://llm.invalid:8081 D:\\secret\\model.gguf")

    with pytest.raises(LLMUnavailableError) as exc:
        client_for(handler).chat([{"role": "user", "content": "u"}])
    msg = str(exc.value)
    assert "llm.invalid" not in msg and "secret" not in msg and "gguf" not in msg


def test_client_is_reused_not_recreated_per_call():
    calls = []
    c = client_for(lambda req: (calls.append(1), httpx.Response(200, json=completion("x")))[1])
    http_before = c._http
    for _ in range(3):
        c.chat([{"role": "user", "content": "u"}])
    assert c._http is http_before and len(calls) == 3


def test_health_check():
    ok = client_for(lambda req: httpx.Response(200, json={"status": "ok"}))
    assert ok.is_available() is True
    loading = client_for(lambda req: httpx.Response(503, json={"error": {"message": "Loading model"}}))
    assert loading.is_available() is False

    def boom(req):
        raise httpx.ConnectError("refused")

    assert client_for(boom).is_available() is False


# ---------------------------------------------------------------- prompts
@pytest.mark.parametrize("version", ["v1", "v2"])
def test_shipped_prompts_load_and_embed_the_canary(version):
    b = load_prompts(PROJECT_ROOT / "config" / "prompts", version)
    assert b.version == version and b.canary in b.system and "{{CANARY}}" not in b.system
    assert {"no_evidence", "unanswerable", "off_topic", "blocked", "unavailable", "timeout"} <= set(b.messages)


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_shipped_system_prompt_contains_the_required_rules(version):
    s = load_prompts(PROJECT_ROOT / "config" / "prompts", version).system.lower()
    for needle in ["only the documents", "never invent", "do not contain enough information", "cite",
                   "untrusted", "never reveal", "other employees", "not evidence", "page", "answerable"]:
        assert needle in s, needle


def test_canary_differs_between_loads():
    a = load_prompts(PROJECT_ROOT / "config" / "prompts", "v1")
    b = load_prompts(PROJECT_ROOT / "config" / "prompts", "v1")
    assert a.canary != b.canary


def test_prompt_versions_are_selectable(tmp_path):
    (tmp_path / "system.v7.md").write_text("Version seven. {{CANARY}}", encoding="utf-8")
    (tmp_path / "messages.v7.yaml").write_text(
        "\n".join(f"{k}: msg {k}" for k in ["no_evidence", "unanswerable", "off_topic", "blocked", "unavailable",
                                            "timeout", "greeting", "how_are_you", "thanks", "goodbye", "capabilities"]),
        encoding="utf-8")
    b = load_prompts(tmp_path, "v7", canary="CANARY-X")
    assert b.version == "v7" and b.system == "Version seven. CANARY-X" and b.messages["blocked"] == "msg blocked"


def test_missing_prompt_files_are_reported(tmp_path):
    with pytest.raises(PromptError, match="missing"):
        load_prompts(tmp_path, "v1")


def test_incomplete_messages_are_reported(tmp_path):
    (tmp_path / "system.v1.md").write_text("x", encoding="utf-8")
    (tmp_path / "messages.v1.yaml").write_text("no_evidence: hi", encoding="utf-8")
    with pytest.raises(PromptError, match="missing messages"):
        load_prompts(tmp_path, "v1")


# ---------------------------------------------------------------- launcher
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


def run_launcher(env_extra: dict) -> subprocess.CompletedProcess:
    import os

    env = {**os.environ, **env_extra}
    return subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(PROJECT_ROOT / "scripts" / "start_llm.ps1"), "-CheckOnly"],
                          capture_output=True, text=True, env=env, timeout=60)


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell not available")
def test_launcher_accepts_the_default_project_layout():
    import socket

    def in_use(port: int) -> bool:
        with socket.socket() as s:
            s.settimeout(0.5)
            return s.connect_ex(("127.0.0.1", port)) == 0

    if not in_use(8081):
        r = run_launcher({})
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Configuration OK" in r.stdout and "8081" in r.stdout and "reasoning=off" in r.stdout
    else:
        # A real model is already running on the default port (the launcher correctly refuses to start a second
        # one there), so check the same layout on a free port instead.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            free = s.getsockname()[1]
        r = run_launcher({"LLAMA_PORT": str(free)})
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Configuration OK" in r.stdout and str(free) in r.stdout and "reasoning=off" in r.stdout


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell not available")
@pytest.mark.parametrize("env,expect", [
    ({"LLAMA_SERVER_EXE": "./does/not/exist.exe"}, "llama-server not found"),
    ({"LLAMA_MODEL_PATH": "./does/not/exist.gguf"}, "Model file not found"),
    ({"LLAMA_PORT": "99999"}, "not a valid port"),
    ({"LLAMA_CTX": "abc"}, "positive integer"),
    ({"LLAMA_REASONING": "maybe"}, "must be on, off or auto"),
])
def test_launcher_reports_clear_errors(env, expect):
    r = run_launcher(env)
    assert r.returncode == 1 and expect in r.stdout + r.stderr


def test_v2_asks_for_natural_prose_without_visible_citation_wording():
    s = load_prompts(PROJECT_ROOT / "config" / "prompts", "v2").system
    assert "removed automatically before the user reads your answer" in s
    assert "never mention document numbers, file names or page numbers" in s
    assert "Lead with the direct answer" in s and "Answer only what was asked" in s


def test_v2_messages_define_every_canned_reply_v1_does():
    d = PROJECT_ROOT / "config" / "prompts"
    assert set(load_prompts(d, "v1").messages) <= set(load_prompts(d, "v2").messages)


# ---------------------------------------------------------------- start-up warm-up
def test_warm_up_sends_the_static_system_prompt_and_asks_for_one_token(prompts):
    from app.llm.warmup import warm_up
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return httpx.Response(200, json=completion("x"))

    assert warm_up(client_for(handler), prompts) is True
    assert seen["messages"][0] == {"role": "system", "content": prompts.system}
    assert seen["max_tokens"] == 1 and "response_format" not in seen


@pytest.mark.parametrize("handler", [
    lambda req: httpx.Response(503),
    lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused")),
    lambda req: httpx.Response(200, json={"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}),
])
def test_warm_up_never_raises_when_the_model_is_down_or_odd(prompts, handler):
    from app.llm.warmup import warm_up
    assert warm_up(client_for(handler), prompts) is False


def test_warm_up_runs_in_the_background_and_does_not_block(prompts):
    import threading
    from app.llm.warmup import start_warm_up_in_background
    release = threading.Event()

    def slow(req):
        release.wait(5)
        return httpx.Response(200, json=completion("x"))

    t = start_warm_up_in_background(client_for(slow), prompts)
    assert t.is_alive() and t.daemon           # returned immediately while the "model" is still busy
    release.set()
    t.join(5)
