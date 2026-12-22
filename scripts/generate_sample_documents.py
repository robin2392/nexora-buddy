"""Generate the fictional Nexora policy documents (PDF, DOCX, TXT) into backend/data/documents.

Usage:  python scripts/generate_sample_documents.py
The manifest (backend/data/documents/manifest.yaml) is maintained by hand and is not touched here.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sample_content import DOCUMENTS  # noqa: E402

OUT_DIR = Path(__file__).resolve().parents[1] / "backend" / "data" / "documents"


def write_pdf(doc: dict, path: Path) -> None:
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(20, 18, 20)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.multi_cell(0, 9, doc["title"], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    first = True
    for heading, paragraphs in doc["sections"]:
        if doc["page_per_section"] and not first:
            pdf.add_page()
        first = False
        pdf.set_font("Helvetica", "B", 13)
        pdf.multi_cell(0, 8, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.set_font("Helvetica", "", 11)
        for p in paragraphs:
            pdf.multi_cell(0, 6, p, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        pdf.ln(3)
    pdf.output(str(path))


def write_docx(doc: dict, path: Path) -> None:
    from docx import Document

    d = Document()
    d.add_heading(doc["title"], level=0)
    for heading, paragraphs in doc["sections"]:
        d.add_heading(heading, level=1)
        for p in paragraphs:
            if p.startswith("- "):
                d.add_paragraph(p[2:], style="List Bullet")
            else:
                d.add_paragraph(p)
    d.save(str(path))


def write_txt(doc: dict, path: Path) -> None:
    lines = [doc["title"], "=" * len(doc["title"]), ""]
    for heading, paragraphs in doc["sections"]:
        lines += [heading, ""]
        for p in paragraphs:
            lines += [p, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


WRITERS = {"pdf": write_pdf, "docx": write_docx, "txt": write_txt}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for doc in DOCUMENTS:
        non_ascii = [c for s in doc["sections"] for p in s[1] for c in p if ord(c) > 127]
        if non_ascii:
            raise SystemExit(f"{doc['file']}: non-ASCII characters in content: {set(non_ascii)}")
        WRITERS[doc["kind"]](doc, OUT_DIR / doc["file"])
        print(f"wrote {doc['file']}")


if __name__ == "__main__":
    main()
