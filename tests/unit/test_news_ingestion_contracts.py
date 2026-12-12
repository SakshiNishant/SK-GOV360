from datetime import datetime, timedelta, timezone

import pytest

from app.services.news_ingestion_contracts import (
    FeedFetchContractError,
    FeedFetchEnvelope,
    build_fetch_provenance,
    news_item_idempotency_key,
)


def make_envelope(**overrides):
    values = {
        "requested_url": "https://example.com/feed",
        "final_url": "https://example.com/feed",
        "status_code": 200,
        "content_type": "application/rss+xml; charset=utf-8",
        "body": b"<rss><channel/></rss>",
        "fetched_at": datetime(2026, 12, 11, 10, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        "redirect_count": 0,
        "etag": '"feed-v1"',
        "last_modified": "Fri, 11 Dec 2026 04:30:00 GMT",
    }
    values.update(overrides)
    return FeedFetchEnvelope(**values)


def test_valid_envelope_normalizes_timestamp_and_builds_bounded_provenance():
    envelope = make_envelope()
    assert envelope.fetched_at.utcoffset() == timedelta(0)
    provenance = build_fetch_provenance(envelope)
    assert provenance["content_type"] == "application/rss+xml"
    assert provenance["redirect_count"] == 0
    assert provenance["etag"] == '"feed-v1"'
    assert "body" not in provenance


@pytest.mark.parametrize("overrides", [
    {"status_code": 301},
    {"status_code": True},
    {"content_type": "text/html"},
    {"body": b""},
    {"body": b"x" * (2 * 1024 * 1024 + 1)},
    {"redirect_count": -1},
    {"redirect_count": 4},
    {"redirect_count": True},
    {"fetched_at": datetime(2026, 12, 11)},
    {"etag": "bad\r\nheader"},
    {"last_modified": "x" * 1025},
    {"final_url": "http://user:pass@example.com/feed"},
])
def test_rejects_invalid_fetch_envelope(overrides):
    with pytest.raises(FeedFetchContractError):
        make_envelope(**overrides)


def test_requires_canonical_urls():
    with pytest.raises(FeedFetchContractError):
        make_envelope(requested_url="https://EXAMPLE.com/feed")


def test_idempotency_key_is_stable_for_canonical_item_url():
    first = news_item_idempotency_key("https://example.com/story")
    second = news_item_idempotency_key("https://example.com/story")
    assert first == second
    assert len(first) == 64


def test_idempotency_key_rejects_noncanonical_or_unsafe_url():
    with pytest.raises(FeedFetchContractError):
        news_item_idempotency_key("https://example.com/story#fragment")
    with pytest.raises(FeedFetchContractError):
        news_item_idempotency_key("file:///etc/passwd")
