import pytest

from apps.documents.ingestion.chunking import (
    ChunkingConfig,
    chunk_document,
    estimate_tokens,
)
from apps.documents.ingestion.extraction import ExtractedDocument, ExtractedPage


def _document(page_texts: list[str]) -> ExtractedDocument:
    pages = []
    parts = []
    cursor = 0
    for number, text in enumerate(page_texts, start=1):
        if parts:
            cursor += 2
        start = cursor
        cursor += len(text)
        parts.append(text)
        pages.append(ExtractedPage(number=number, text=text, char_start=start, char_end=cursor))
    return ExtractedDocument(
        text="\n\n".join(parts),
        pages=pages,
        page_count=len(page_texts),
        metadata={},
    )


def _paragraphs(count: int, words_per_paragraph: int = 18) -> str:
    return "\n\n".join(
        " ".join(f"paragraph{index}word{word}" for word in range(words_per_paragraph))
        for index in range(count)
    )


def test_offsets_slice_exact_chunk_content():
    extracted = _document([_paragraphs(12), _paragraphs(8)])
    config = ChunkingConfig(size_chars=320, overlap_chars=60, min_chars=40)

    chunks = chunk_document(extracted, config)

    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.content == extracted.text[chunk.char_start : chunk.char_end]
        assert chunk.content
        assert chunk.token_count == estimate_tokens(chunk.content)
        assert chunk.char_end > chunk.char_start


def test_chunks_respect_page_boundaries_and_carry_page_numbers():
    extracted = _document([_paragraphs(10), _paragraphs(10)])
    config = ChunkingConfig(size_chars=300, overlap_chars=40, min_chars=30)

    chunks = chunk_document(extracted, config)

    assert {chunk.page_start for chunk in chunks} == {1, 2}
    for chunk in chunks:
        assert chunk.page_start == chunk.page_end
        page = extracted.pages[chunk.page_start - 1]
        assert chunk.char_start >= page.char_start
        assert chunk.char_end <= page.char_end


def test_consecutive_chunks_overlap_within_a_page():
    extracted = _document([_paragraphs(14)])
    config = ChunkingConfig(size_chars=420, overlap_chars=80, min_chars=30)

    chunks = chunk_document(extracted, config)

    assert len(chunks) >= 3
    for previous, current in zip(chunks, chunks[1:], strict=False):
        assert current.char_start < previous.char_end
        overlap = extracted.text[current.char_start : previous.char_end]
        assert overlap


def test_size_is_respected_except_for_absorbed_tail():
    extracted = _document([_paragraphs(20)])
    config = ChunkingConfig(size_chars=400, overlap_chars=50, min_chars=60)

    chunks = chunk_document(extracted, config)

    for chunk in chunks[:-1]:
        assert len(chunk.content) <= config.size_chars + config.min_chars


def test_one_long_paragraph_is_split_without_dropping_text():
    text = " ".join(f"word{index}" for index in range(800))
    extracted = _document([text])
    config = ChunkingConfig(size_chars=300, overlap_chars=30, min_chars=20)

    chunks = chunk_document(extracted, config)

    assert len(chunks) > 5
    assert chunks[0].content.startswith("word0")
    assert chunks[-1].content.endswith("word799")
    for chunk in chunks:
        assert chunk.content in text


def test_page_boundaries_can_be_disabled():
    extracted = _document(["alpha " * 80, "beta " * 80])
    config = ChunkingConfig(
        size_chars=500,
        overlap_chars=50,
        min_chars=20,
        respect_page_boundaries=False,
    )

    chunks = chunk_document(extracted, config)
    crossing = [chunk for chunk in chunks if chunk.page_start != chunk.page_end]
    assert crossing, "at least one chunk should cross the page boundary"


def test_chunk_indexes_are_sequential():
    extracted = _document([_paragraphs(9)])
    chunks = chunk_document(
        extracted, ChunkingConfig(size_chars=350, overlap_chars=40, min_chars=20)
    )
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


@pytest.mark.parametrize(
    "config",
    [
        ChunkingConfig(size_chars=100),
        ChunkingConfig(size_chars=500, overlap_chars=500),
        ChunkingConfig(size_chars=500, overlap_chars=-1),
    ],
)
def test_invalid_configuration_is_rejected(config):
    with pytest.raises(ValueError):
        config.validated()
