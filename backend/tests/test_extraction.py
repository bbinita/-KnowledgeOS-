from pathlib import Path

import pymupdf
import pytest

from apps.documents.ingestion.extraction import (
    ExtractionError,
    extract_document,
    normalize_text,
)

pytestmark = pytest.mark.django_db


def _make_pdf(path: Path, page_texts: list[str], *, title: str = "Test paper") -> Path:
    pdf = pymupdf.open()
    pdf.set_metadata({"title": title, "author": "KnowledgeOS test"})
    for text in page_texts:
        page = pdf.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 523, 720), text, fontsize=11)
    pdf.save(path)
    pdf.close()
    return path


def test_pdf_extraction_is_page_aware_and_offsets_slice_text(tmp_path):
    path = _make_pdf(
        tmp_path / "paper.pdf",
        [
            "Page one explains retrieval augmented generation and citations.",
            "Page two discusses embeddings, cosine similarity and vector indexes.",
        ],
    )

    extracted = extract_document(path, mime_type="application/pdf")

    assert extracted.page_count == 2
    assert [page.number for page in extracted.pages] == [1, 2]
    assert "retrieval augmented generation" in extracted.pages[0].text
    assert "cosine similarity" in extracted.pages[1].text

    for page in extracted.pages:
        assert extracted.text[page.char_start : page.char_end] == page.text

    assert extracted.metadata["extractor"] == "pymupdf"
    assert extracted.metadata["title"] == "Test paper"
    assert extracted.metadata["word_count"] > 10


def test_text_extraction_normalizes_line_endings_and_preserves_content(tmp_path):
    path = tmp_path / "notes.md"
    path.write_bytes(
        b"# Notes\r\n\r\n\r\nFirst paragraph.  \r\nSecond line with enough text to index.\r\n"
    )

    extracted = extract_document(path, mime_type="text/markdown")

    assert extracted.page_count == 1
    assert "\r" not in extracted.text
    assert "\n\n\n" not in extracted.text
    assert extracted.text.startswith("# Notes\n\nFirst paragraph.")
    page = extracted.pages[0]
    assert extracted.text[page.char_start : page.char_end] == page.text


def test_corrupt_pdf_is_rejected(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4\nnot actually a pdf")

    with pytest.raises(ExtractionError, match="could not be opened"):
        extract_document(path, mime_type="application/pdf")


def test_pdf_without_selectable_text_is_rejected(tmp_path):
    path = _make_pdf(tmp_path / "blank.pdf", ["   "])

    with pytest.raises(ExtractionError, match="No selectable text"):
        extract_document(path, mime_type="application/pdf")


def test_short_text_is_rejected(tmp_path):
    path = tmp_path / "tiny.txt"
    path.write_text("short", encoding="utf-8")

    with pytest.raises(ExtractionError, match="enough text"):
        extract_document(path, mime_type="text/plain")


def test_normalize_text_strips_control_bytes():
    assert normalize_text("hello\x00\x07world\r\n\r\nthere") == "helloworld\n\nthere"
