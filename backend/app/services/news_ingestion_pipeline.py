"""Side-effect-free orchestration for secure RSS fetch, parse and provenance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.news_ingestion_contracts import build_fetch_provenance
from app.services.news_fetcher import RSSFeedFetcher
from app.services.rss_ingestion import ParsedFeedItem, parse_rss_atom


@dataclass(frozen=True)
class RSSIngestionPreview:
    """Validated preview only; no persistence, queueing or source mutation."""

    requested_url: str
    final_url: str
    items: tuple[ParsedFeedItem, ...]
    provenance: dict[str, str | int]


async def fetch_and_parse_feed(
    url: str,
    *,
    fetcher: RSSFeedFetcher | None = None,
    max_items: int = 100,
) -> RSSIngestionPreview:
    """Fetch a feed with the hardened transport, parse it, and retain provenance."""
    active_fetcher = fetcher or RSSFeedFetcher()
    envelope = await active_fetcher.fetch(url)
    items = parse_rss_atom(
        envelope.body,
        feed_url=envelope.final_url,
        max_items=max_items,
    )
    return RSSIngestionPreview(
        requested_url=envelope.requested_url,
        final_url=envelope.final_url,
        items=tuple(items),
        provenance=build_fetch_provenance(envelope),
    )
