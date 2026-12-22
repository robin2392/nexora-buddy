"""Presentation of model answers."""
import re

_ANY_MARKER = re.compile(r"[ \t]*\[\s*\d{1,3}(?:\s*[,;]\s*\d{1,3})*\s*\]")


def clean_answer(text: str) -> str:
    """Remove citation markers ("[2]", "[1][3]", "[1, 2]") and tidy the spacing they leave behind."""
    text = _ANY_MARKER.sub("", text)
    text = "\n".join(re.sub(r"[ \t]{2,}", " ", line).rstrip() for line in text.splitlines())
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
