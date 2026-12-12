"""Bounded, side-effect-free RSS/Atom parsing for News Monitoring.

Network fetching, scheduling and persistence are deliberately separate. This
parser accepts bytes supplied by a trusted fetch adapter and never performs I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re
from typing import Iterable
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

from app.services.news_monitoring import canonicalize_url

MAX_FEED_BYTES = 2 * 1024 * 1024
MAX_FEED_ITEMS = 100
MAX_FIELD_CHARS = 4000
_FORBIDDEN_XML = re.compile(br"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


class FeedParseError(ValueError):
    """Feed is malformed, oversized, unsupported, or unsafe to parse."""


@dataclass(frozen=True)
class ParsedFeedItem:
    canonical_url: str
    headline: str
    summary: str | None
    published_at: datetime | None


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        cleaned = data.strip()
        if cleaned:
            self.parts.append(cleaned)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ET.Element, names: Iterable[str]) -> str | None:
    wanted = {name.lower() for name in names}
    for child in list(element):
        if _local_name(child.tag) in wanted:
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return None


def _plain_text(value: str | None) -> str | None:
    if not value:
        return None
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
        result = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    except Exception:
        result = re.sub(r"<[^>]*>", " ", value)
        result = re.sub(r"\s+", " ", result).strip()
    return result[:MAX_FIELD_CHARS] or None


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value.strip())
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _entry_link(entry: ET.Element, feed_url: str) -> str | None:
    for child in list(entry):
        if _local_name(child.tag) != "link":
            continue
        href = child.attrib.get("href")
        rel = child.attrib.get("rel", "alternate")
        if href and rel in {"alternate", ""}:
            return urljoin(feed_url, href.strip())
        if child.text and child.text.strip():
            return urljoin(feed_url, child.text.strip())
    return None


def parse_rss_atom(
    payload: bytes,
    *,
    feed_url: str,
    max_items: int = MAX_FEED_ITEMS,
) -> list[ParsedFeedItem]:
    """Parse RSS 2.0 or Atom 1.0 without fetching URLs or resolving entities."""
    if not isinstance(payload, bytes) or not payload:
        raise FeedParseError("Feed body must be non-empty bytes")
    if not isinstance(feed_url, str) or not feed_url.strip():
        raise FeedParseError("Feed URL must be a non-empty HTTP or HTTPS URL")
    try:
        feed_url = canonicalize_url(feed_url)
    except Exception as exc:
        raise FeedParseError("Feed URL must be a valid HTTP or HTTPS URL") from exc
    if len(payload) > MAX_FEED_BYTES:
        raise FeedParseError("Feed exceeds the maximum allowed size")
    # Accept UTF-8 XML only; reject NULs so UTF-16/UTF-32 cannot bypass the byte-level DTD/entity guard.
    if b"\x00" in payload:
        raise FeedParseError("Feed XML must use UTF-8 encoding")
    try:
        payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FeedParseError("Feed XML must use valid UTF-8 encoding") from exc
    if _FORBIDDEN_XML.search(payload):
        raise FeedParseError("DTD and entity declarations are not allowed")
    if isinstance(max_items, bool) or not isinstance(max_items, int) or not 1 <= max_items <= MAX_FEED_ITEMS:
        raise FeedParseError("Invalid item limit")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise FeedParseError("Feed XML is malformed") from exc

    root_name = _local_name(root.tag)
    if root_name == "rss":
        channel = next((node for node in list(root) if _local_name(node.tag) == "channel"), None)
        entries = [] if channel is None else [node for node in list(channel) if _local_name(node.tag) == "item"]
    elif root_name == "feed":
        entries = [node for node in list(root) if _local_name(node.tag) == "entry"]
    else:
        raise FeedParseError("Only RSS 2.0 and Atom feeds are supported")

    results: list[ParsedFeedItem] = []
    seen: set[str] = set()
    for entry in entries[:max_items]:
        title = _child_text(entry, {"title"})
        raw_link = _entry_link(entry, feed_url)
        if not title or not raw_link:
            continue
        try:
            canonical_url = canonicalize_url(raw_link)
        except Exception:
            continue
        if len(canonical_url) > 2048:
            continue
        if canonical_url in seen:
            continue
        seen.add(canonical_url)
        summary = _child_text(entry, {"description", "summary", "content", "encoded"})
        published = _child_text(entry, {"pubdate", "published", "updated", "date"})
        results.append(
            ParsedFeedItem(
                canonical_url=canonical_url,
                headline=_plain_text(title) or "Untitled",
                summary=_plain_text(summary),
                published_at=_parse_date(published),
            )
        )
    return results
