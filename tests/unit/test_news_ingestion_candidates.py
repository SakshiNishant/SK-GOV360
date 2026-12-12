from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.services.news_ingestion_candidates import (
    NewsCandidateContractError,
    build_news_item_candidates,
)
from app.services.news_ingestion_pipeline import RSSIngestionPreview
from app.services.rss_ingestion import ParsedFeedItem


def make_preview():
    return RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(
            ParsedFeedItem(
                canonical_url="https://news.example.org/one",
                headline="  " + ("A" * 600) + "  ",
                summary="A summary",
                published_at=datetime(2026, 12, 11, tzinfo=timezone.utc),
            ),
            ParsedFeedItem(
                canonical_url="https://news.example.org/two",
                headline="Second",
                summary=None,
                published_at=None,
            ),
        ),
        provenance={"status_code": 200},
    )


def test_builds_scoped_candidates_and_bounds_headline():
    source, constituency, actor, area = uuid4(), uuid4(), uuid4(), uuid4()
    candidates = build_news_item_candidates(
        make_preview(), source_id=source, constituency_id=constituency,
        captured_by_id=actor, language="mr", area_id=area,
    )
    assert len(candidates) == 2
    assert candidates[0].source_id == source
    assert candidates[0].constituency_id == constituency
    assert candidates[0].area_id == area
    assert candidates[0].captured_by_id == actor
    assert candidates[0].language == "mr"
    assert len(candidates[0].headline) == 500
    assert candidates[0].status == "captured"


@pytest.mark.parametrize("field,value", [
    ("source_id", "not-a-uuid"),
    ("constituency_id", None),
    ("captured_by_id", "system"),
])
def test_rejects_invalid_identity_context(field, value):
    kwargs = {
        "source_id": uuid4(), "constituency_id": uuid4(),
        "captured_by_id": uuid4(), "language": "en",
    }
    kwargs[field] = value
    with pytest.raises(NewsCandidateContractError):
        build_news_item_candidates(make_preview(), **kwargs)


def test_rejects_unsupported_language():
    with pytest.raises(NewsCandidateContractError):
        build_news_item_candidates(
            make_preview(), source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="fr",
        )


def test_rejects_unvalidated_preview():
    with pytest.raises(NewsCandidateContractError):
        build_news_item_candidates(
            object(), source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )


def test_area_is_optional_but_must_be_uuid():
    with pytest.raises(NewsCandidateContractError):
        build_news_item_candidates(
            make_preview(), source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en", area_id="area",
        )


def test_rejects_noncanonical_url_in_preview():
    preview = RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(ParsedFeedItem(
            canonical_url="HTTPS://NEWS.EXAMPLE.ORG/a",
            headline="Headline", summary=None, published_at=None,
        ),),
        provenance={},
    )
    with pytest.raises(NewsCandidateContractError, match="already be canonicalized"):
        build_news_item_candidates(
            preview, source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )


def test_rejects_naive_published_timestamp():
    preview = RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(ParsedFeedItem(
            canonical_url="https://news.example.org/a",
            headline="Headline", summary=None,
            published_at=datetime(2026, 12, 11),
        ),),
        provenance={},
    )
    with pytest.raises(NewsCandidateContractError, match="timezone-aware"):
        build_news_item_candidates(
            preview, source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )


@pytest.mark.parametrize("language", [None, [], {}, "fr"])
def test_rejects_non_string_or_unsupported_language(language):
    with pytest.raises(NewsCandidateContractError, match="language"):
        build_news_item_candidates(
            make_preview(), source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language=language,
        )


def test_rejects_preview_with_more_than_contract_item_limit():
    preview = make_preview()
    oversized = RSSIngestionPreview(
        requested_url=preview.requested_url,
        final_url=preview.final_url,
        items=preview.items * 51,
        provenance=preview.provenance,
    )
    with pytest.raises(NewsCandidateContractError, match="item collection"):
        build_news_item_candidates(
            oversized, source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )


def test_rejects_invalid_candidate_field_types():
    preview = RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(ParsedFeedItem(
            canonical_url="https://news.example.org/a",
            headline=123, summary=None, published_at=None,
        ),),
        provenance={},
    )
    with pytest.raises(NewsCandidateContractError, match="headline"):
        build_news_item_candidates(
            preview, source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )


def test_candidate_summary_is_bounded_to_parser_contract():
    preview = RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(ParsedFeedItem(
            canonical_url="https://news.example.org/a",
            headline="Headline", summary="S" * 5000, published_at=None,
        ),),
        provenance={},
    )
    candidates = build_news_item_candidates(
        preview, source_id=uuid4(), constituency_id=uuid4(),
        captured_by_id=uuid4(), language="en",
    )
    assert len(candidates[0].summary) == 4000


def test_rejects_canonical_url_exceeding_news_item_storage_limit():
    preview = RSSIngestionPreview(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        items=(ParsedFeedItem(
            canonical_url="https://news.example.org/" + ("a" * 2050),
            headline="Headline", summary=None, published_at=None,
        ),),
        provenance={},
    )
    with pytest.raises(NewsCandidateContractError, match="storage limit"):
        build_news_item_candidates(
            preview, source_id=uuid4(), constituency_id=uuid4(),
            captured_by_id=uuid4(), language="en",
        )