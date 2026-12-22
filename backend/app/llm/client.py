"""Client for the local llama.cpp server (OpenAI-compatible API). This is the only code that talks to the model.

One long-lived HTTP client per process; the model itself is loaded once by the llama.cpp server, never per request.
Nothing here ever contacts anything but the configured local URL, and error messages never echo URLs or paths.
"""
import json
import logging
import time
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger("nexora.llm")


class LLMError(RuntimeError):
    """Base class. Messages are safe to show to users."""


class LLMUnavailableError(LLMError):
    """Server not running, still loading the model, or returned a server error."""


class LLMTimeoutError(LLMError):
    pass


class LLMResponseError(LLMError):
    """The server answered, but not with something usable."""


@dataclass(frozen=True)
class LLMResult:
    content: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None
    parsed: dict | None = field(default=None, repr=False)  # set when a JSON schema was requested


class LLMClient:
    def __init__(self, base_url: str, model: str, *, temperature: float = 0.2, max_tokens: int = 500,
                 timeout_seconds: float = 180, enable_thinking: bool = False, reasoning_budget: int | None = 0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.enable_thinking = enable_thinking
        self.reasoning_budget = reasoning_budget
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/", transport=transport,
            timeout=httpx.Timeout(timeout_seconds, connect=5.0),
        )

    # ------------------------------------------------------------------ health
    def is_available(self) -> bool:
        """True when the server answers its health check (the model is loaded)."""
        try:
            root = str(self._http.base_url).removesuffix("v1/")
            r = self._http.get(root + "health", timeout=3.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    # ------------------------------------------------------------------ chat
    def chat(self, messages: list[dict], *, json_schema: dict | None = None, temperature: float | None = None,
             max_tokens: int | None = None) -> LLMResult:
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "stream": False,
            # Per-request switch so thinking stays off even when the server was started without --reasoning off.
            "chat_template_kwargs": {"enable_thinking": self.enable_thinking},
        }
        if not self.enable_thinking and self.reasoning_budget is not None:
            # Hard stop. Without it Gemma 4 sometimes starts "Thinking Process: ..." anyway (depending on how the
            # prompt is worded), spends the whole token budget on it and returns no answer after a minute.
            payload["reasoning_budget_tokens"] = self.reasoning_budget
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "response", "strict": True, "schema": json_schema},
            }

        started = time.perf_counter()
        try:
            resp = self._http.post("chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            logger.error("LLM timeout after %.0fs", time.perf_counter() - started)
            raise LLMTimeoutError("The assistant took too long to respond. Please try again.") from exc
        except httpx.HTTPError as exc:
            logger.error("LLM unreachable: %s", type(exc).__name__)
            raise LLMUnavailableError("The assistant is not available right now. Please try again later.") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code >= 500 or resp.status_code == 503:
            logger.error("LLM server error status=%s", resp.status_code)
            raise LLMUnavailableError("The assistant is not available right now. Please try again later.")
        if resp.status_code != 200:
            logger.error("LLM rejected request status=%s", resp.status_code)
            raise LLMResponseError("The assistant could not process this request.")

        try:
            body = resp.json()
            choice = body["choices"][0]
            content = choice["message"].get("content") or ""
            finish = choice.get("finish_reason")
            usage = body.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            logger.error("LLM returned malformed response body")
            raise LLMResponseError("The assistant returned an unreadable response.") from exc

        if not content.strip():
            # Typically: the whole token budget went into hidden reasoning, or generation was cut off.
            logger.error("LLM returned empty content finish_reason=%s", finish)
            raise LLMResponseError("The assistant did not produce an answer. Please try again.")

        parsed = None
        if json_schema is not None:
            try:
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise ValueError("not an object")
            except ValueError as exc:
                logger.error("LLM returned invalid JSON finish_reason=%s", finish)
                raise LLMResponseError("The assistant returned an unreadable response.") from exc

        return LLMResult(content=content, latency_ms=latency_ms, prompt_tokens=usage.get("prompt_tokens"),
                         completion_tokens=usage.get("completion_tokens"), finish_reason=finish, parsed=parsed)

    def close(self) -> None:
        self._http.close()
