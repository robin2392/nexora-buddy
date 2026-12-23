"""Turns a short conversation into {action, date, reason} with LangChain. This is the ONLY module that imports
LangChain's model client, and it does so lazily on first use.

It talks to the same local llama.cpp server as the rest of the app, using the same JSON-schema mechanism, with
thinking switched off exactly as in app/llm/client.py. Failures are mapped onto the app's own LLM errors so the
API's existing 502/503/504 handling applies unchanged.
"""
import os
import threading
from datetime import date

from app.agents.actions.schemas import ActionExtraction
from app.llm.client import LLMResponseError, LLMTimeoutError, LLMUnavailableError


class LangChainExtractor:
    def __init__(self, base_url: str, model: str, system_template: str, *, temperature: float = 0.1,
                 max_tokens: int = 200, timeout_seconds: float = 180, enable_thinking: bool = False,
                 reasoning_budget: int | None = 0) -> None:
        self.base_url, self.model, self.system_template = base_url, model, system_template
        self.temperature, self.max_tokens, self.timeout_seconds = temperature, max_tokens, timeout_seconds
        self.enable_thinking, self.reasoning_budget = enable_thinking, reasoning_budget
        self._chain = None
        self._lock = threading.Lock()

    def _build(self):
        # The app is fully local: make sure no tracing service is ever contacted, whatever the environment says.
        for var in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
            os.environ.setdefault(var, "false")
        from langchain_openai import ChatOpenAI

        body: dict = {"chat_template_kwargs": {"enable_thinking": self.enable_thinking}}
        if not self.enable_thinking and self.reasoning_budget is not None:
            body["reasoning_budget_tokens"] = self.reasoning_budget
        llm = ChatOpenAI(base_url=self.base_url, api_key="not-needed", model=self.model, temperature=self.temperature,
                         max_tokens=self.max_tokens, timeout=self.timeout_seconds, max_retries=0, extra_body=body)
        return llm.with_structured_output(ActionExtraction, method="json_schema", strict=True)

    def extract(self, thread: list[tuple[str, str]], today: date) -> ActionExtraction:
        """`thread` is [(role, text), ...] for the open conversation about one request, oldest first."""
        with self._lock:
            if self._chain is None:
                self._chain = self._build()
        import openai

        system = self.system_template.replace("{today_name}", f"{today:%A}").replace("{today_iso}", today.isoformat())
        messages = [("system", system)] + [("human" if r == "user" else "ai", c) for r, c in thread]
        try:
            result = self._chain.invoke(messages)
        except openai.APITimeoutError as exc:
            raise LLMTimeoutError("The assistant took too long to respond. Please try again.") from exc
        except openai.APIConnectionError as exc:
            raise LLMUnavailableError("The assistant is not available right now. Please try again in a few minutes.") from exc
        except openai.APIStatusError as exc:
            if exc.status_code >= 500:
                raise LLMUnavailableError("The assistant is not available right now. Please try again in a few minutes.") from exc
            raise LLMResponseError("The assistant returned an unusable response.") from exc
        except Exception as exc:  # noqa: BLE001 - parse/validation problems in the model's output
            raise LLMResponseError("The assistant returned an unusable response.") from exc
        if not isinstance(result, ActionExtraction):
            raise LLMResponseError("The assistant returned an unusable response.")
        return result
