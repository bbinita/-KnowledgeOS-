import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("apps.documents.extraction")

# Control bytes are stripped; newlines and tabs are structure and stay.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+\n")
_MANY_NEWLINES_RE = re.compile(r"\n{3,}")

MIN_MEANINGFUL_CHARS = 40


class ExtractionError(Exception):
    """Raised when a file cannot be turned into usable text.

    The message is safe to persist on the document and show to a user.
    """

    def __init__(self, message: str, *, retryable: bool = False):
        self.message = message
        self.retryable = retryable
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedPage:
    number: int
    text: str
    char_start: int
    char_end: int


@dataclass
class ExtractedDocument:
    text: str
    pages: list[ExtractedPage]
    page_count: int
    metadata: dict = field(default_factory=dict)


def normalize_text(text: str) -> str:
    """Make whitespace and line endings predictable without rewriting content."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_RE.sub("", text)
    text = text.replace("\ufeff", "")
    text = _TRAILING_SPACE_RE.sub("\n", text)
    text = _MANY_NEWLINES_RE.sub("\n\n", text)
    return text.strip()


def extract_document(path: Path, *, mime_type: str) -> ExtractedDocument:
    path = Path(path)
    if not path.is_file():
        raise ExtractionError("The stored file is missing.")
    if mime_type == "application/pdf" or path.suffix.lower() == ".pdf":
        return _extract_pdf(path)
    return _extract_text(path)


def _extract_pdf(path: Path) -> ExtractedDocument:
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise ExtractionError("PDF support is not installed.", retryable=True) from exc

    try:
        pdf = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError("This PDF could not be opened. It may be corrupted.") from exc

    try:
        if pdf.needs_pass:
            raise ExtractionError("Password-protected PDFs are not supported.")
        if pdf.page_count == 0:
            raise ExtractionError("The PDF has no pages.")

        page_texts = [normalize_text(page.get_text("text")) for page in pdf]
        metadata = _pdf_metadata(pdf.metadata)
        page_count = pdf.page_count
    finally:
        pdf.close()

    if sum(len(text) for text in page_texts) < MIN_MEANINGFUL_CHARS:
        raise ExtractionError(
            "No selectable text was found in this PDF. It may be a scanned image; "
            "OCR is not supported yet."
        )

    extracted = _assemble(page_texts, page_count=page_count, metadata=metadata)
    extracted.metadata["extractor"] = "pymupdf"
    logger.info(
        "document.extracted",
        extra={
            "pages": page_count,
            "chars": len(extracted.text),
            "mime_type": "application/pdf",
        },
    )
    return extracted


def _extract_text(path: Path) -> ExtractedDocument:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ExtractionError("The stored file could not be read.", retryable=True) from exc

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError("Text files must be UTF-8 encoded.") from exc

    normalized = normalize_text(text)
    if len(normalized) < MIN_MEANINGFUL_CHARS:
        raise ExtractionError("This file does not contain enough text to index.")

    extracted = _assemble([normalized], page_count=1, metadata={"encoding": "utf-8"})
    extracted.metadata["extractor"] = "text"
    logger.info(
        "document.extracted",
        extra={"pages": 1, "chars": len(extracted.text), "mime_type": "text"},
    )
    return extracted


def _assemble(page_texts: list[str], *, page_count: int, metadata: dict) -> ExtractedDocument:
    """Join pages while keeping character offsets valid against the full text.

    Chunk offsets are stored in the database and used for citation inspection.
    They must slice the exact text that was embedded, so the join separator is
    counted explicitly here rather than inferred later.
    """
    parts: list[str] = []
    pages: list[ExtractedPage] = []
    cursor = 0

    for number, text in enumerate(page_texts, start=1):
        if not text:
            continue
        if parts:
            cursor += 2  # the "\n\n" separator
        start = cursor
        cursor += len(text)
        parts.append(text)
        pages.append(ExtractedPage(number=number, text=text, char_start=start, char_end=cursor))

    full_text = "\n\n".join(parts)
    if not full_text:
        raise ExtractionError("No extractable text was found.")

    metadata = {
        **metadata,
        "page_count": page_count,
        "char_count": len(full_text),
        "word_count": len(full_text.split()),
    }
    return ExtractedDocument(
        text=full_text,
        pages=pages,
        page_count=page_count,
        metadata=metadata,
    )


def _pdf_metadata(raw: dict | None) -> dict:
    raw = raw or {}
    allowed = ("title", "author", "subject", "keywords", "creator", "producer")
    return {key: str(raw[key]).strip() for key in allowed if raw.get(key) and str(raw[key]).strip()}
