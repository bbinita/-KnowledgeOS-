import re
from dataclasses import dataclass, replace

from django.conf import settings

from .extraction import ExtractedDocument, ExtractedPage

TOKEN_RE = re.compile(r"\w+|[^\w\s]")
SENTENCE_END_RE = re.compile(r"[.!?][\"')\]]?\s+")


@dataclass(frozen=True)
class ChunkingConfig:
    size_chars: int = 1400
    overlap_chars: int = 200
    min_chars: int = 120
    respect_page_boundaries: bool = True

    @classmethod
    def from_settings(cls) -> "ChunkingConfig":
        return cls(
            size_chars=settings.CHUNK_SIZE_CHARS,
            overlap_chars=settings.CHUNK_OVERLAP_CHARS,
            min_chars=settings.CHUNK_MIN_CHARS,
            respect_page_boundaries=settings.CHUNK_RESPECT_PAGE_BOUNDARIES,
        )

    def validated(self) -> "ChunkingConfig":
        if self.size_chars < 200:
            raise ValueError("CHUNK_SIZE_CHARS must be at least 200.")
        if self.overlap_chars < 0 or self.overlap_chars >= self.size_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must be >= 0 and smaller than the chunk size.")
        if self.min_chars < 0:
            raise ValueError("CHUNK_MIN_CHARS cannot be negative.")
        return self


@dataclass(frozen=True)
class ChunkDraft:
    chunk_index: int
    content: str
    token_count: int
    page_start: int | None
    page_end: int | None
    char_start: int
    char_end: int


def estimate_tokens(text: str) -> int:
    """Conservative token estimate used for prompt budgeting.

    It counts words plus punctuation, which over-estimates compared with BPE
    tokenizers. The exact prompt/completion counts come from the provider's
    usage object and are stored on the query record.
    """
    return max(1, len(TOKEN_RE.findall(text)))


def chunk_document(
    extracted: ExtractedDocument, config: ChunkingConfig | None = None
) -> list[ChunkDraft]:
    """Split extracted text into overlapping, citation-friendly chunks.

    Design choices:
      - page-aware by default, so a citation can say "page 4" without guessing;
      - break at paragraph, then sentence, then word boundaries;
      - never split a chunk across pages in page-aware mode;
      - absorb a short tail into the previous chunk instead of emitting a
        near-empty chunk that retrieves poorly.
    """
    config = (config or ChunkingConfig.from_settings()).validated()

    if config.respect_page_boundaries:
        drafts: list[ChunkDraft] = []
        for page in extracted.pages:
            for local_start, local_end in _chunk_block(page.text, config):
                content = page.text[local_start:local_end].strip()
                if not content:
                    continue
                # Re-trim offsets to the stripped content so offsets always
                # slice exactly what was embedded.
                lead = len(page.text[local_start:local_end]) - len(
                    page.text[local_start:local_end].lstrip()
                )
                trail = len(page.text[local_start:local_end]) - len(
                    page.text[local_start:local_end].rstrip()
                )
                char_start = page.char_start + local_start + lead
                char_end = page.char_start + local_end - trail
                local_content = page.text[char_start - page.char_start : char_end - page.char_start]
                drafts.append(
                    ChunkDraft(
                        chunk_index=0,
                        content=local_content,
                        token_count=estimate_tokens(content),
                        page_start=page.number,
                        page_end=page.number,
                        char_start=char_start,
                        char_end=char_end,
                    )
                )
    else:
        drafts = []
        for local_start, local_end in _chunk_block(extracted.text, config):
            content = extracted.text[local_start:local_end].strip()
            if not content:
                continue
            snippet = extracted.text[local_start:local_end]
            lead = len(snippet) - len(snippet.lstrip())
            trail = len(snippet) - len(snippet.rstrip())
            char_start = local_start + lead
            char_end = local_end - trail
            page_start, page_end = _pages_for_range(extracted.pages, char_start, char_end)
            drafts.append(
                ChunkDraft(
                    chunk_index=0,
                    content=extracted.text[char_start:char_end],
                    token_count=estimate_tokens(content),
                    page_start=page_start,
                    page_end=page_end,
                    char_start=char_start,
                    char_end=char_end,
                )
            )

    return [
        replace(draft, chunk_index=index) for index, draft in enumerate(drafts) if draft.content
    ]


def _chunk_block(text: str, config: ChunkingConfig) -> list[tuple[int, int]]:
    """Return non-overlapping-then-overlapping (start, end) windows for one block."""
    if not text:
        return []

    windows: list[tuple[int, int]] = []
    start = 0
    length = len(text)

    while start < length:
        remaining = length - start
        if remaining <= config.size_chars + config.min_chars:
            end = length
        else:
            limit = start + config.size_chars
            floor = start + int(config.size_chars * 0.55)
            end = _boundary_before(text, floor, limit)
            if end <= start:
                end = limit

        windows.append((start, end))
        if end >= length:
            break

        next_start = max(end - config.overlap_chars, start + 1)
        # Do not begin a chunk in the middle of a word: walk to whitespace.
        while next_start < length and not text[next_start - 1].isspace():
            next_start += 1
        if next_start >= end:
            next_start = end
        start = next_start

    return windows


def _boundary_before(text: str, floor: int, limit: int) -> int:
    """Find the best natural boundary in [floor, limit], favouring paragraphs."""
    window = text[floor:limit]

    paragraph = window.rfind("\n\n")
    if paragraph != -1:
        return floor + paragraph + 2

    last_sentence_end = -1
    for match in SENTENCE_END_RE.finditer(window):
        last_sentence_end = match.end()
    if last_sentence_end != -1:
        return floor + last_sentence_end

    space = window.rfind(" ")
    if space != -1:
        return floor + space + 1

    return limit


def _pages_for_range(
    pages: list[ExtractedPage], start: int, end: int
) -> tuple[int | None, int | None]:
    overlapping = [page for page in pages if page.char_start < end and page.char_end > start]
    if not overlapping:
        return (pages[0].number if pages else None, pages[-1].number if pages else None)
    return overlapping[0].number, overlapping[-1].number
