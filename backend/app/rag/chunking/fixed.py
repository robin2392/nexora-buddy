"""Fixed-size chunking with overlap. Knows nothing about files, embeddings or the vector store."""
from dataclasses import dataclass

from app.rag.ingestion.extractors import ExtractedDocument

MIN_CHUNK_SIZE = 50
_SEPARATORS = ("\n\n", ". ", "? ", "! ", "\n", " ")  # in order of preference


@dataclass(frozen=True)
class TextChunk:
    text: str
    page_number: int | None
    chunk_index: int  # position within the whole document


class FixedSizeChunker:
    """Windows of ~chunk_size characters; each chunk re-reads the last ~overlap characters of the previous one.

    A window prefers to end at a paragraph, sentence or word boundary (searched only within its last 40%),
    and the next window starts on a word boundary, so chunks rarely begin or end mid-word.
    Chunks never span pages, which keeps page references exact.
    """

    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        if chunk_size < MIN_CHUNK_SIZE:
            raise ValueError(f"chunk_size must be at least {MIN_CHUNK_SIZE}, got {chunk_size}.")
        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError(f"chunk_overlap must be >= 0 and < chunk_size ({chunk_size}), got {chunk_overlap}.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_text(self, text: str) -> list[str]:
        n = len(text)
        pieces: list[str] = []
        start = 0
        while start < n:
            end = min(start + self.chunk_size, n)
            if end < n:
                end = self._boundary(text, start, end)
            piece = text[start:end].strip()
            if piece:
                pieces.append(piece)
            if end >= n:
                break
            nxt = end - self.chunk_overlap
            if nxt <= start:  # guarantee forward progress
                nxt = end
            while 0 < nxt < end and not text[nxt - 1].isspace() and not text[nxt].isspace():
                nxt += 1  # move to a word boundary
            start = nxt
        return pieces

    def _boundary(self, text: str, start: int, end: int) -> int:
        lower = start + int(self.chunk_size * 0.6)
        for sep in _SEPARATORS:
            idx = text.rfind(sep, lower, end)
            if idx != -1:
                return idx + len(sep)
        return end

    def chunk_document(self, doc: ExtractedDocument) -> list[TextChunk]:
        chunks: list[TextChunk] = []
        for page in doc.pages:
            for piece in self.split_text(page.text):
                chunks.append(TextChunk(text=piece, page_number=page.page_number, chunk_index=len(chunks)))
        return chunks
