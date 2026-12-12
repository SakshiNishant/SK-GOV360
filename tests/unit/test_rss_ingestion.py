from datetime import timezone

import pytest

from app.services.rss_ingestion import FeedParseError, parse_rss_atom


def test_parse_rss_items_normalizes_links_dates_and_html():
    payload = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <item><title>  <b>Local</b> update </title>
        <link>/news/1</link><description><![CDATA[<p>Useful <b>details</b></p>]]></description>
        <pubDate>Tue, 10 Dec 2024 12:30:00 +0530</pubDate>
      </item>
      <item><title>Duplicate</title><link>https://example.com/news/1</link></item>
    </channel></rss>"""
    items = parse_rss_atom(payload, feed_url="https://example.com/rss")
    assert len(items) == 1
    assert items[0].canonical_url == "https://example.com/news/1"
    assert items[0].headline == "Local update"
    assert items[0].summary == "Useful details"
    assert items[0].published_at is not None
    assert items[0].published_at.utcoffset().total_seconds() == 0


def test_parse_atom_namespace_and_relative_link():
    payload = b"""<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>Atom story</title><link href="/story/2" rel="alternate"/>
      <summary>Short summary</summary><updated>2024-12-10T08:00:00Z</updated></entry>
    </feed>"""
    items = parse_rss_atom(payload, feed_url="https://example.com/feed")
    assert len(items) == 1
    assert items[0].canonical_url == "https://example.com/story/2"
    assert items[0].published_at.tzinfo == timezone.utc


@pytest.mark.parametrize("payload", [
    b"",
    b"<rss><channel>",
    b'<!DOCTYPE x [<!ENTITY y "boom">]><rss/>',
    b"<html/>",
])
def test_rejects_empty_malformed_entity_and_unsupported_xml(payload):
    with pytest.raises(FeedParseError):
        parse_rss_atom(payload, feed_url="https://example.com/rss")


def test_rejects_oversized_feed():
    with pytest.raises(FeedParseError):
        parse_rss_atom(b"x" * (2 * 1024 * 1024 + 1), feed_url="https://example.com/rss")


def test_skips_invalid_or_missing_entry_links_and_caps_items():
    payload = b"""<rss><channel>
      <item><title>Missing link</title></item>
      <item><title>Bad link</title><link>javascript:alert(1)</link></item>
      <item><title>Valid</title><link>https://example.com/valid</link></item>
    </channel></rss>"""
    items = parse_rss_atom(payload, feed_url="https://example.com/rss", max_items=3)
    assert [item.headline for item in items] == ["Valid"]


@pytest.mark.parametrize("feed_url", [
    "file:///etc/passwd",
    "javascript:alert(1)",
    "https://user:pass@example.com/feed",
    "https://example.com:bad/feed",
])
def test_rejects_invalid_feed_base_url(feed_url):
    with pytest.raises(FeedParseError):
        parse_rss_atom(b"<rss><channel/></rss>", feed_url=feed_url)


@pytest.mark.parametrize("max_items", [True, False, 0, 101, 1.5, "10"])
def test_rejects_invalid_item_limit(max_items):
    with pytest.raises(FeedParseError):
        parse_rss_atom(b"<rss><channel/></rss>", feed_url="https://example.com/feed", max_items=max_items)


def test_feed_item_limit_is_enforced_before_processing():
    entries = b"".join(
        f"<item><title>Story {index}</title><link>https://example.com/{index}</link></item>".encode()
        for index in range(105)
    )
    payload = b"<rss><channel>" + entries + b"</channel></rss>"
    items = parse_rss_atom(payload, feed_url="https://example.com/feed")
    assert len(items) == 100

@pytest.mark.parametrize("payload", [
    "<!DOCTYPE rss><rss><channel/></rss>".encode("utf-16"),
    b"<rss><channel>\xff</channel></rss>",
    b"<rss>\x00</rss>",
])
def test_rejects_non_utf8_or_nul_xml_before_entity_scan(payload):
    with pytest.raises(FeedParseError, match="UTF-8"):
        parse_rss_atom(payload, feed_url="https://example.com/rss")


def test_skips_entry_with_url_exceeding_news_item_storage_limit():
    long_url = "https://example.com/" + ("a" * 2050)
    payload = (
        "<rss><channel><item><title>Too long</title><link>"
        + long_url
        + "</link></item></channel></rss>"
    ).encode()
    assert parse_rss_atom(payload, feed_url="https://example.com/rss") == []