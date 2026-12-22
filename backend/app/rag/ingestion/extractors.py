"""Text extraction for PDF, DOCX and TXT. Pure functions: no database, vector store or API imports."""
import re
from dataclasses import dataclass
from pathlib import Path

MAX_FILE_BYTES = 20 * 1024 * 1024
SUPPORTED_TYPES = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}


class IngestionError(Exception):
    """Base class for problems with a source document."""


class UnsupportedFormatError(IngestionError):
    pass


class MalformedDocumentError(IngestionError):
    pass


class EmptyDocumentError(IngestionError):
    pass


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None  # 1-based for PDFs; None where the format has no pages
    text: str


@dataclass(frozen=True)
class ExtractedDocument:
    file_type: str
    pages: list[ExtractedPage]


def file_type_of(path: Path) -> str:
    try:
        return SUPPORTED_TYPES[path.suffix.lower()]
    except KeyError:
        raise UnsupportedFormatError(
            f"Unsupported file type '{path.suffix}' for {path.name}. Supported: PDF, DOCX, TXT."
        ) from None


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _extract_pdf(path: Path) -> list[ExtractedPage]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise MalformedDocumentError(f"{path.name} is encrypted and cannot be read.")
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            text = _clean(page.extract_text() or "")
            if text:
                pages.append(ExtractedPage(number, text))
        return pages
    except IngestionError:
        raise
    except Exception as exc:  # pypdf raises many different error types for broken files
        raise MalformedDocumentError(f"{path.name} is not a readable PDF ({type(exc).__name__}).") from exc


def _extract_docx(path: Path) -> list[ExtractedPage]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(str(path))
        lines: list[str] = []
        for child in doc.element.body.iterchildren():
            if child.tag.endswith("}p"):
                lines.append(Paragraph(child, doc).text)
            elif child.tag.endswith("}tbl"):
                for row in Table(child, doc).rows:
                    cells: list[str] = []
                    for cell in row.cells:  # merged cells repeat; drop consecutive duplicates
                        value = cell.text.strip()
                        if value and (not cells or cells[-1] != value):
                            cells.append(value)
                    if cells:
                        lines.append(" | ".join(cells))
    except Exception as exc:
        raise MalformedDocumentError(f"{path.name} is not a readable DOCX ({type(exc).__name__}).") from exc
    text = _clean("\n".join(lines))
    return [ExtractedPage(None, text)] if text else []


def _extract_txt(path: Path) -> list[ExtractedPage]:
    raw = path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise MalformedDocumentError(f"{path.name} looks like a binary file, not text.")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = _clean(raw.decode(encoding))
            break
        except UnicodeDecodeError:
            continue
    else:
        raise MalformedDocumentError(f"{path.name} could not be decoded as text.")
    return [ExtractedPage(None, text)] if text else []


_EXTRACTORS = {"pdf": _extract_pdf, "docx": _extract_docx, "txt": _extract_txt}


def extract_text(path: Path) -> ExtractedDocument:
    """Extract text page by page. Raises an IngestionError subclass on any problem."""
    path = Path(path)
    file_type = file_type_of(path)
    if not path.is_file():
        raise MalformedDocumentError(f"File not found: {path.name}")
    size = path.stat().st_size
    if size == 0:
        raise EmptyDocumentError(f"{path.name} is empty.")
    if size > MAX_FILE_BYTES:
        raise MalformedDocumentError(f"{path.name} exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB limit.")
    pages = _EXTRACTORS[file_type](path)
    if not pages:
        raise EmptyDocumentError(f"{path.name} contains no extractable text (scanned or blank document?).")
    return ExtractedDocument(file_type=file_type, pages=pages)
