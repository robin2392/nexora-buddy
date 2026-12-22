import pytest

from app.rag.chunking.fixed import FixedSizeChunker
from app.rag.ingestion.extractors import ExtractedDocument, ExtractedPage

WORDS = ("policy leave annual casual sick holiday office laptop access request approval manager "
         "onboarding checklist payroll benefits insurance learning budget").split()


def sample_text(n_words: int) -> str:
    return " ".join(f"{WORDS[i % len(WORDS)]}{i}" for i in range(n_words))


def test_chunks_respect_size_limit():
    text = sample_text(600)
    chunks = FixedSizeChunker(200, 40).split_text(text)
    assert len(chunks) > 5
    assert all(0 < len(c) <= 200 for c in chunks)


def test_consecutive_chunks_overlap():
    text = sample_text(600)
    chunker = FixedSizeChunker(200, 50)
    chunks = chunker.split_text(text)
    for prev, nxt in zip(chunks, chunks[1:]):
        probe = " ".join(nxt.split()[:2])  # the first words of the next chunk...
        assert probe in prev, "next chunk must start inside the previous chunk (overlap)"
    # overlap never exceeds the configured amount
    for prev, nxt in zip(chunks, chunks[1:]):
        shared = max(k for k in range(1, len(nxt) + 1) if prev.endswith(nxt[:k])) if any(
            prev.endswith(nxt[:k]) for k in range(1, len(nxt) + 1)) else 0
        assert shared <= 50


def test_zero_overlap_has_no_shared_text():
    chunks = FixedSizeChunker(100, 0).split_text(sample_text(200))
    rebuilt = " ".join(chunks)
    assert rebuilt.split() == sample_text(200).split()


def test_no_text_is_lost():
    text = sample_text(500)
    chunks = FixedSizeChunker(180, 40).split_text(text)
    seen = set(" ".join(chunks).split())
    assert seen == set(text.split())


def test_short_text_is_one_chunk():
    assert FixedSizeChunker(800, 150).split_text("A short policy sentence.") == ["A short policy sentence."]


def test_blank_text_gives_no_chunks():
    assert FixedSizeChunker(800, 150).split_text("   \n\n  ") == []


def test_prefers_sentence_and_word_boundaries():
    text = ("Employees accrue two days of annual leave every month. " * 30).strip()
    chunks = FixedSizeChunker(300, 60).split_text(text)
    assert all(c.endswith(".") for c in chunks[:-1]), "windows should end at sentence boundaries when possible"
    assert all(c.split()[0] in text.split() for c in chunks), "no chunk starts mid-word"


def test_long_unbroken_token_still_terminates():
    chunks = FixedSizeChunker(100, 20).split_text("x" * 1000)
    assert len(chunks) > 5 and all(len(c) <= 100 for c in chunks)


@pytest.mark.parametrize("size,overlap", [(10, 0), (100, 100), (100, 150), (100, -1)])
def test_invalid_configuration_is_rejected(size, overlap):
    with pytest.raises(ValueError):
        FixedSizeChunker(size, overlap)


def test_chunk_document_keeps_page_numbers_and_global_index():
    doc = ExtractedDocument("pdf", [
        ExtractedPage(1, sample_text(80)),
        ExtractedPage(3, sample_text(80)),
    ])
    chunks = FixedSizeChunker(200, 30).chunk_document(doc)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    pages = [c.page_number for c in chunks]
    assert set(pages) == {1, 3}
    assert pages == sorted(pages), "pages stay in order"
    assert 2 not in pages


def test_chunks_never_span_pages():
    doc = ExtractedDocument("pdf", [ExtractedPage(1, "alpha " * 40), ExtractedPage(2, "omega " * 40)])
    for c in FixedSizeChunker(100, 20).chunk_document(doc):
        assert ("alpha" in c.text) != ("omega" in c.text)


def test_page_less_documents_have_none_page():
    chunks = FixedSizeChunker(100, 10).chunk_document(ExtractedDocument("txt", [ExtractedPage(None, sample_text(60))]))
    assert chunks and all(c.page_number is None for c in chunks)


def test_chunking_is_deterministic():
    text = sample_text(300)
    assert FixedSizeChunker(200, 40).split_text(text) == FixedSizeChunker(200, 40).split_text(text)
