import hashlib

import pytest

from app.services.document_processing.chunker import (
    TextSegment,
    chunk_text_segments,
)


def test_empty_segments_return_no_chunks():
    assert chunk_text_segments([]) == ()


def test_whitespace_only_segments_return_no_chunks():
    result = chunk_text_segments([
        TextSegment("   "),
        TextSegment("\n\t"),
    ])

    assert result == ()


def test_single_segment_creates_one_chunk():
    result = chunk_text_segments([
        TextSegment("This is a simple document.")
    ])

    assert len(result) == 1
    assert result[0].chunk_index == 0
    assert result[0].content == "This is a simple document."
    assert result[0].page_start is None
    assert result[0].page_end is None


def test_chunk_hash_is_sha256_of_exact_content():
    result = chunk_text_segments([
        TextSegment("मराठी मजकूर आणि English text")
    ])

    expected = hashlib.sha256(
        result[0].content.encode("utf-8")
    ).hexdigest()

    assert result[0].content_hash == expected
    assert len(result[0].content_hash) == 64


def test_preserves_pdf_page_ranges():
    result = chunk_text_segments([
        TextSegment("पहिल्या पानावरील मजकूर", page_number=1),
        TextSegment("दुसऱ्या पानावरील मजकूर", page_number=2),
    ])

    assert len(result) == 1
    assert result[0].page_start == 1
    assert result[0].page_end == 2


def test_docx_segments_have_no_page_numbers():
    result = chunk_text_segments([
        TextSegment("पहिला परिच्छेद"),
        TextSegment("दुसरा परिच्छेद"),
    ])

    assert len(result) == 1
    assert result[0].page_start is None
    assert result[0].page_end is None


def test_large_text_is_split_with_overlap():
    text = " ".join(f"word{i}" for i in range(100))

    result = chunk_text_segments(
        [TextSegment(text)],
        max_chars=100,
        overlap_chars=20,
    )

    assert len(result) > 1
    assert all(len(item.content) <= 100 for item in result)

    assert any(
        left.content[-20:] in right.content
        for left, right in zip(result, result[1:])
    )


def test_chunk_indices_are_sequential():
    text = " ".join(f"word{i}" for i in range(100))

    result = chunk_text_segments(
        [TextSegment(text)],
        max_chars=100,
        overlap_chars=20,
    )

    assert [item.chunk_index for item in result] == list(range(len(result)))


def test_word_count_is_whitespace_based():
    result = chunk_text_segments([
        TextSegment("एक दोन three four")
    ])

    assert result[0].token_count == 4


def test_invalid_chunk_size_is_rejected():
    with pytest.raises(ValueError):
        chunk_text_segments(
            [TextSegment("sample")],
            max_chars=0,
        )


def test_invalid_overlap_is_rejected():
    with pytest.raises(ValueError):
        chunk_text_segments(
            [TextSegment("sample")],
            max_chars=10,
            overlap_chars=10,
        )


def test_invalid_page_number_is_rejected():
    with pytest.raises(ValueError):
        chunk_text_segments([
            TextSegment("sample", page_number=0)
        ])


def test_non_segment_input_is_rejected():
    with pytest.raises(TypeError):
        chunk_text_segments(["not a segment"])

# EDGE_CASE_HARDENING_TESTS_V1

@pytest.mark.parametrize("value", [True, False, 1.5, "10", None])
def test_rejects_non_integer_chunk_size(value):
    with pytest.raises(ValueError):
        chunk_text_segments([TextSegment("sample")], max_chars=value)


@pytest.mark.parametrize("value", [True, 1.5, "2", None])
def test_rejects_non_integer_overlap(value):
    with pytest.raises(ValueError):
        chunk_text_segments(
            [TextSegment("sample")],
            max_chars=10,
            overlap_chars=value,
        )


@pytest.mark.parametrize("value", [None, 10, 1.5, True])
def test_rejects_non_string_segment_text(value):
    with pytest.raises(TypeError):
        chunk_text_segments([TextSegment(value)])


@pytest.mark.parametrize("value", [True, 1.5, "2", 0, -1])
def test_rejects_invalid_page_number_types_and_values(value):
    with pytest.raises(ValueError):
        chunk_text_segments([
            TextSegment("sample", page_number=value)
        ])


def test_chunk_boundary_recognizes_tabs_as_whitespace():
    result = chunk_text_segments(
        [TextSegment("alpha\tbeta\tgamma")],
        max_chars=10,
        overlap_chars=0,
    )

    assert len(result) > 1
    assert result[0].content == "alpha"
