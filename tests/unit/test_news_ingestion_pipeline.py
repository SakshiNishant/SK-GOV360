from datetime import datetime, timezone

import pytest

from app.services.news_ingestion_contracts import FeedFetchEnvelope
from app.services.news_ingestion_pipeline import fetch_and_parse_feed
from app.services.news_fetcher import RSSFetchError


FEED = b"""<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item><title>First &amp; verified</title><link>/story/1</link>
    <description><![CDATA[<p>Summary text</p>]]></description>
    <pubDate>Fri, 11 Dec 2026 05:00:00 GMT</pubDate></item>
  <item><title>Second</title><link>https://news.example.org/story/2</link></item>
</channel></rss>"""


class FakeFetcher:
    def __init__(self, envelope=None, error=None):
        self.envelope = envelope
        self.error = error
        self.called_with = None

    async def fetch(self, url):
        self.called_with = url
        if self.error:
            raise self.error
        return self.envelope


def envelope(body=FEED):
    return FeedFetchEnvelope(
        requested_url="https://feeds.example.org/rss",
        final_url="https://news.example.org/feeds/current.xml",
        status_code=200,
        content_type="application/rss+xml; charset=utf-8",
        body=body,
        fetched_at=datetime(2026, 12, 11, 5, tzinfo=timezone.utc),
        redirect_count=1,
        etag='"feed-v1"',
    )


@pytest.mark.anyio
async def test_pipeline_fetches_parses_relative_links_and_preserves_provenance():
    fetcher = FakeFetcher(envelope())
    result = await fetch_and_parse_feed("https://feeds.example.org/rss", fetcher=fetcher)

    assert fetcher.called_with == "https://feeds.example.org/rss"
    assert result.requested_url == "https://feeds.example.org/rss"
    assert result.final_url == "https://news.example.org/feeds/current.xml"
    assert len(result.items) == 2
    assert result.items[0].canonical_url == "https://news.example.org/story/1"
    assert result.items[0].headline == "First & verified"
    assert result.items[0].summary == "Summary text"
    assert result.items[0].published_at == datetime(2026, 12, 11, 5, tzinfo=timezone.utc)
    assert result.provenance["redirect_count"] == 1
    assert result.provenance["etag"] == '"feed-v1"'
    assert "body" not in result.provenance


@pytest.mark.anyio
async def test_pipeline_respects_item_limit():
    result = await fetch_and_parse_feed(
        "https://feeds.example.org/rss", fetcher=FakeFetcher(envelope()), max_items=1
    )
    assert len(result.items) == 1


@pytest.mark.anyio
async def test_pipeline_propagates_fetch_failure_without_partial_result():
    fetcher = FakeFetcher(error=RSSFetchError("blocked"))
    with pytest.raises(RSSFetchError, match="blocked"):
        await fetch_and_parse_feed("https://feeds.example.org/rss", fetcher=fetcher)
