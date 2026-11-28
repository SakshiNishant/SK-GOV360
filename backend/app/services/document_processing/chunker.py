from dataclasses import dataclass
import hashlib
from typing import Iterable


DEFAULT_CHUNK_SIZE = 4000
DEFAULT_CHUNK_OVERLAP = 400


@dataclass(frozen=True)
class TextSegment:
    """A source text segment with optional PDF page information."""

    text: str
    page_number: int | None = None


@dataclass(frozen=True)
class TextChunk:
    """A deterministic text chunk ready for database persistence."""

    chunk_index: int
    content: str
    content_hash: str
    page_start: int | None
    page_end: int | None
    token_count: int


def _word_count(text: str) -> int:
    """Return a whitespace-based word estimate, not model tokenizer tokens."""
    return len(text.split())


def _choose_chunk_end(
    text: str,
    start: int,
    max_chars: int,
) -> int:
    hard_end = min(start + max_chars, len(text))

    if hard_end == len(text):
        return hard_end

    window = text[start:hard_end]
    minimum_boundary = max_chars // 2

    boundary = max(
        (
            index
            for index, character in enumerate(window)
            if character.isspace()
        ),
        default=-1,
    )

    if boundary > 0 and boundary >= minimum_boundary:
        return start + boundary

    return hard_end


def chunk_text_segments(
    segments: Iterable[TextSegment],
    *,
    max_chars: int = DEFAULT_CHUNK_SIZE,
    overlap_chars: int = DEFAULT_CHUNK_OVERLAP,
) -> tuple[TextChunk, ...]:
    """
    Convert ordered text segments into deterministic overlapping chunks.

    PDF page numbers are retained as page_start/page_end.
    DOCX segments can use page_number=None.

    Chunk boundaries prefer whitespace where practical. Content hashes
    are SHA-256 hashes of the exact stored chunk content.
    """
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise ValueError("max_chars must be an integer.")

    if isinstance(overlap_chars, bool) or not isinstance(overlap_chars, int):
        raise ValueError("overlap_chars must be an integer.")

    if max_chars < 1:
        raise ValueError("max_chars must be at least 1.")

    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError(
            "overlap_chars must be >= 0 and smaller than max_chars."
        )

    parts: list[str] = []
    page_ranges: list[tuple[int, int, int]] = []
    cursor = 0

    for segment in segments:
        if not isinstance(segment, TextSegment):
            raise TypeError("segments must contain TextSegment instances.")

        if not isinstance(segment.text, str):
            raise TypeError("TextSegment.text must be a string.")

        if segment.page_number is not None and (
            isinstance(segment.page_number, bool)
            or not isinstance(segment.page_number, int)
            or segment.page_number < 1
        ):
            raise ValueError("page_number must be a positive integer when provided.")

        content = segment.text.strip()

        if not content:
            continue

        if parts:
            parts.append("\n")
            cursor += 1

        start = cursor
        parts.append(content)
        cursor += len(content)

        if segment.page_number is not None:
            page_ranges.append((start, cursor, segment.page_number))

    combined_text = "".join(parts)

    if not combined_text:
        return ()

    chunks: list[TextChunk] = []
    start = 0

    while start < len(combined_text):
        end = _choose_chunk_end(combined_text, start, max_chars)
        content = combined_text[start:end].strip()

        if content:
            overlapping_pages = [
                page
                for range_start, range_end, page in page_ranges
                if range_start < end and range_end > start
            ]

            page_start = min(overlapping_pages) if overlapping_pages else None
            page_end = max(overlapping_pages) if overlapping_pages else None

            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    content=content,
                    content_hash=hashlib.sha256(
                        content.encode("utf-8")
                    ).hexdigest(),
                    page_start=page_start,
                    page_end=page_end,
                    token_count=_word_count(content),
                )
            )

        if end >= len(combined_text):
            break

        next_start = end - overlap_chars

        if next_start <= start:
            next_start = end

        start = next_start

    return tuple(chunks)
