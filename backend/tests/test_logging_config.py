import io
import logging

import pytest

from app.observability.logging_config import _HANDLER_NAME, configure_logging
from app.observability import request_context


@pytest.fixture
def clean_nexora_logger():
    logger = logging.getLogger("nexora")
    saved = (logger.level, list(logger.handlers))
    logger.handlers = [h for h in logger.handlers if h.get_name() != _HANDLER_NAME]
    yield logger
    logger.setLevel(saved[0])
    logger.handlers = saved[1]


def test_configure_logging_is_idempotent(clean_nexora_logger):
    configure_logging("INFO")
    configure_logging("INFO")
    assert sum(h.get_name() == _HANDLER_NAME for h in clean_nexora_logger.handlers) == 1


def test_info_lines_of_child_loggers_are_emitted_with_the_request_id(clean_nexora_logger):
    configure_logging("INFO")
    handler = next(h for h in clean_nexora_logger.handlers if h.get_name() == _HANDLER_NAME)
    buf = io.StringIO()
    handler.setStream(buf)
    token = request_context._request_id.set("abc123def456")
    try:
        logging.getLogger("nexora.chat").info("outcome=answered chunks=3")
    finally:
        request_context._request_id.reset(token)
    line = buf.getvalue()
    assert "[req=abc123def456]" in line and "nexora.chat" in line and "outcome=answered" in line


def test_level_is_respected_and_unknown_level_falls_back_to_info(clean_nexora_logger):
    configure_logging("WARNING")
    assert clean_nexora_logger.level == logging.WARNING
    clean_nexora_logger.handlers = [h for h in clean_nexora_logger.handlers if h.get_name() != _HANDLER_NAME]
    configure_logging("not-a-level")
    assert clean_nexora_logger.level == logging.INFO
