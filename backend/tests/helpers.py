"""Builders for throwaway documents used by the RAG tests."""
from pathlib import Path


def make_pdf(path: Path, pages: list[str]) -> Path:
    from fpdf import FPDF

    pdf = FPDF()
    for text in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        if text:
            pdf.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))
    return path


def make_docx(path: Path, paragraphs: list[str], table: list[list[str]] | None = None) -> Path:
    from docx import Document

    d = Document()
    for p in paragraphs:
        d.add_paragraph(p)
    if table:
        t = d.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                t.cell(r, c).text = value
    d.save(str(path))
    return path


class FakeLLM:
    """Scripted stand-in for the llama.cpp client. MOCKED: no model runs. Records every prompt it receives.

    `responder(messages) -> dict | Exception | str`: a dict is returned as the model's parsed JSON, a str as raw
    (unparsed) content, an Exception is raised. Used both as a well-behaved model and as an adversarial one.
    """

    def __init__(self, responder=None):
        self.calls: list[list[dict]] = []
        self.responder = responder or (lambda messages: model_answer("Default answer [1]."))
        self.available = True

    def chat(self, messages, *, json_schema=None, **kwargs):
        import json

        from app.llm.client import LLMResult

        self.calls.append(messages)
        out = self.responder(messages)
        if isinstance(out, Exception):
            raise out
        if isinstance(out, str):
            return LLMResult(content=out, latency_ms=7, parsed=None)
        return LLMResult(content=json.dumps(out), latency_ms=7, prompt_tokens=321, completion_tokens=45, parsed=out)

    def is_available(self) -> bool:
        return self.available

    @property
    def last_prompt(self) -> str:
        return self.calls[-1][1]["content"]

    @property
    def last_system(self) -> str:
        return self.calls[-1][0]["content"]


def model_answer(text="Answer [1].", sources=(1,), answerable=True, intent="knowledge") -> dict:
    return {"intent": intent, "answerable": answerable, "answer": text, "sources": list(sources)}


def clear_chroma_cache() -> None:
    """Chroma caches one in-process system per path; clear it so a 'new' client really reopens from disk."""
    try:
        from chromadb.api.shared_system_client import SharedSystemClient
    except ImportError:  # older layout
        from chromadb.api.client import SharedSystemClient
    SharedSystemClient.clear_system_cache()


def make_txt(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_bytes(text.encode(encoding))
    return path


class FakeExtractor:
    """Scripted stand-in for the LangChain extractor. MOCKED: no model runs. Records every thread it receives.

    `script` is a list of ActionExtraction values returned in order (the last one repeats)."""

    def __init__(self, *script):
        self.script = list(script)
        self.threads: list[list[tuple[str, str]]] = []

    def extract(self, thread, today):
        self.threads.append(thread)
        item = self.script[min(len(self.threads), len(self.script)) - 1]
        if isinstance(item, Exception):
            raise item
        return item
