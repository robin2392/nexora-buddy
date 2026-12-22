"""Application logging: every `nexora.*` logger writes one line that carries the request id.

uvicorn only configures its own loggers, so without this the application's INFO lines
(chat diagnostics, retrieval timings) are silently dropped.
"""
import logging

from app.observability.request_context import get_request_id

_HANDLER_NAME = "nexora-console"


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


def configure_logging(level: str = "INFO") -> None:
    """Idempotent. Falls back to INFO when the level name is not recognised."""
    resolved = logging.getLevelName(str(level).upper())
    if not isinstance(resolved, int):
        resolved = logging.INFO
    logger = logging.getLogger("nexora")
    logger.setLevel(resolved)
    if any(h.get_name() == _HANDLER_NAME for h in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.set_name(_HANDLER_NAME)
    handler.addFilter(_RequestIdFilter())
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s [req=%(request_id)s] %(message)s")
    )
    logger.addHandler(handler)
