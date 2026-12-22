import pytest

from app.rag.ingestion.extractors import (EmptyDocumentError, MalformedDocumentError,
                                          UnsupportedFormatError, extract_text, file_type_of)
from tests.helpers import make_docx, make_pdf, make_txt


def test_pdf_extraction_keeps_page_numbers(tmp_path):
    p = make_pdf(tmp_path / "a.pdf", ["Alpha page one text.", "Beta page two text.", "Gamma page three text."])
    doc = extract_text(p)
    assert doc.file_type == "pdf"
    assert [(pg.page_number, pg.text) for pg in doc.pages] == [
        (1, "Alpha page one text."), (2, "Beta page two text."), (3, "Gamma page three text.")]


def test_pdf_blank_pages_are_skipped_but_numbering_is_preserved(tmp_path):
    p = make_pdf(tmp_path / "a.pdf", ["First page", "", "Third page"])
    assert [pg.page_number for pg in extract_text(p).pages] == [1, 3]


def test_docx_extraction_includes_paragraphs_and_tables(tmp_path):
    p = make_docx(tmp_path / "a.docx", ["Intro paragraph", "Second paragraph"],
                  table=[["Level", "Band"], ["L1", "4.5 to 7 LPA"]])
    doc = extract_text(p)
    assert doc.file_type == "docx"
    assert len(doc.pages) == 1 and doc.pages[0].page_number is None
    text = doc.pages[0].text
    assert "Intro paragraph" in text and "Second paragraph" in text
    assert "L1 | 4.5 to 7 LPA" in text


def test_txt_extraction_utf8_bom_and_cp1252(tmp_path):
    assert extract_text(make_txt(tmp_path / "a.txt", "\ufeffHello\r\nWorld")).pages[0].text == "Hello\nWorld"
    cp = make_txt(tmp_path / "b.txt", "Caf\u00e9 policy", encoding="cp1252")
    assert extract_text(cp).pages[0].text == "Caf\u00e9 policy"


def test_extension_is_case_insensitive(tmp_path):
    assert extract_text(make_txt(tmp_path / "A.TXT", "hello")).file_type == "txt"


def test_unsupported_format(tmp_path):
    f = tmp_path / "slides.pptx"
    f.write_bytes(b"x")
    with pytest.raises(UnsupportedFormatError, match="Unsupported file type"):
        extract_text(f)
    with pytest.raises(UnsupportedFormatError):
        file_type_of(tmp_path / "noextension")


@pytest.mark.parametrize("name", ["a.pdf", "a.docx", "a.txt"])
def test_zero_byte_file_is_empty(tmp_path, name):
    f = tmp_path / name
    f.write_bytes(b"")
    with pytest.raises(EmptyDocumentError):
        extract_text(f)


def test_whitespace_only_txt_is_empty(tmp_path):
    with pytest.raises(EmptyDocumentError):
        extract_text(make_txt(tmp_path / "a.txt", "  \n\n   \t\n"))


def test_pdf_without_text_is_empty(tmp_path):
    with pytest.raises(EmptyDocumentError, match="no extractable text"):
        extract_text(make_pdf(tmp_path / "blank.pdf", ["", ""]))


def test_empty_docx_is_empty(tmp_path):
    with pytest.raises(EmptyDocumentError):
        extract_text(make_docx(tmp_path / "e.docx", []))


def test_malformed_pdf(tmp_path):
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"this is definitely not a pdf" * 20)
    with pytest.raises(MalformedDocumentError, match="not a readable PDF"):
        extract_text(f)


def test_truncated_pdf(tmp_path):
    good = make_pdf(tmp_path / "good.pdf", ["Some text on a page"]).read_bytes()
    bad = tmp_path / "trunc.pdf"
    bad.write_bytes(good[: len(good) // 3])
    with pytest.raises((MalformedDocumentError, EmptyDocumentError)):
        extract_text(bad)


def test_malformed_docx(tmp_path):
    f = tmp_path / "bad.docx"
    f.write_bytes(b"PK this is not really a zip" * 10)
    with pytest.raises(MalformedDocumentError, match="not a readable DOCX"):
        extract_text(f)


def test_binary_txt_is_rejected(tmp_path):
    f = tmp_path / "bin.txt"
    f.write_bytes(b"\x00\x01\x02\x03binary" * 50)
    with pytest.raises(MalformedDocumentError, match="binary"):
        extract_text(f)


def test_missing_file(tmp_path):
    with pytest.raises(MalformedDocumentError, match="not found"):
        extract_text(tmp_path / "nope.txt")


def test_error_messages_do_not_leak_full_paths(tmp_path):
    f = tmp_path / "secret_dir" / "x.pdf"
    f.parent.mkdir()
    f.write_bytes(b"junk" * 30)
    with pytest.raises(MalformedDocumentError) as e:
        extract_text(f)
    assert "secret_dir" not in str(e.value)
