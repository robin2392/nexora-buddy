"""Prime the model server's prompt cache with the (static) system prompt at start-up.

llama.cpp keeps the processed prompt prefix in a slot. Every chat request begins with the same system prompt, so
if it is already processed, the first real question after a restart does not pay ~20 s of CPU time to re-read it.
Best effort only: it runs in the background and never delays or fails start-up.
"""
import logging
import threading

from app.llm.client import LLMClient, LLMError
from app.llm.prompts import PromptBundle

logger = logging.getLogger("nexora.llm")


def warm_up(client: LLMClient, prompts: PromptBundle) -> bool:
    try:
        result = client.chat(
            [{"role": "system", "content": prompts.system}, {"role": "user", "content": "Hello"}], max_tokens=1)
        logger.info("model warm-up done prompt_tokens=%s latency_ms=%s", result.prompt_tokens, result.latency_ms)
        return True
    except LLMError as exc:
        # An empty 1-token reply counts as an error in the client; the cache is primed either way.
        logger.info("model warm-up finished (%s)", type(exc).__name__)
        return False
    except Exception:  # noqa: BLE001 - never let a warm-up problem reach start-up
        logger.warning("model warm-up skipped", exc_info=True)
        return False


def start_warm_up_in_background(client: LLMClient, prompts: PromptBundle) -> threading.Thread:
    thread = threading.Thread(target=warm_up, args=(client, prompts), name="llm-warmup", daemon=True)
    thread.start()
    return thread
