"""Persistence-neutral candidate contracts for RSS-to-NewsItem ingestion.

No database writes occur here. A future adapter must atomically enforce source
activity, constituency/area validity, URL uniqueness, provenance storage, and
lease-generation fencing.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from uuid import UUID

from app.services.news_ingestion_pipeline import RSSIngestionPreview
from app.services.news_monitoring import canonicalize_url
from app.services.rss_ingestion import ParsedFeedItem

SUPPORTED_LANGUAGES = frozenset({"mr", "hi", "en", "unknown"})
MAX_HEADLINE_CHARS = 500
MAX_SUMMARY_CHARS = 4000
MAX_CANDIDATE_ITEMS = 100


class NewsCandidateContractError(ValueError):
    """Candidate context or item violates the News Monitoring contract."""


@dataclass(frozen=True)
class NewsItemCandidate:
    source_id: UUID
    canonical_url: str
    headline: str
    summary: str | None
    language: str
    published_at: datetime | None
    constituency_id: UUID
    area_id: UUID | None
    captured_by_id: UUID
    status: str = "captured"


def build_news_item_candidates(
    preview: RSSIngestionPreview,
    *,
    source_id: UUID,
    constituency_id: UUID,
    captured_by_id: UUID,
    language: str,
    area_id: UUID | None = None,
) -> tuple[NewsItemCandidate, ...]:
    """Map parsed feed entries to bounded, explicitly scoped write candidates."""
    for name, value in (
        ("source_id", source_id),
        ("constituency_id", constituency_id),
        ("captured_by_id", captured_by_id),
    ):
        if not isinstance(value, UUID):
            raise NewsCandidateContractError(f"{name} must be a UUID")
    if area_id is not None and not isinstance(area_id, UUID):
        raise NewsCandidateContractError("area_id must be a UUID or None")
    if not isinstance(language, str) or language not in SUPPORTED_LANGUAGES:
        raise NewsCandidateContractError("Unsupported News Monitoring language")
    if not isinstance(preview, RSSIngestionPreview):
        raise NewsCandidateContractError("A validated RSS ingestion preview is required")
    if not isinstance(preview.items, tuple) or len(preview.items) > MAX_CANDIDATE_ITEMS:
        raise NewsCandidateContractError("Preview item collection exceeds the permitted contract")

    candidates: list[NewsItemCandidate] = []
    seen: set[str] = set()
    for item in preview.items:
        if not isinstance(item, ParsedFeedItem):
            raise NewsCandidateContractError("Preview contains an invalid feed item")
        if not isinstance(item.headline, str):
            raise NewsCandidateContractError("Preview headline must be text")
        if item.summary is not None and not isinstance(item.summary, str):
            raise NewsCandidateContractError("Preview summary must be text or None")
        if item.published_at is not None and not isinstance(item.published_at, datetime):
            raise NewsCandidateContractError("Published timestamp must be a datetime or None")
        try:
            url = canonicalize_url(item.canonical_url)
        except Exception as exc:
            raise NewsCandidateContractError("Preview contains an invalid canonical URL") from exc
        if url != item.canonical_url:
            raise NewsCandidateContractError("Preview URL must already be canonicalized")
        if len(url) > 2048:
            raise NewsCandidateContractError("Canonical URL exceeds the NewsItem storage limit")
        if item.published_at is not None and (
            item.published_at.tzinfo is None or item.published_at.utcoffset() is None
        ):
            raise NewsCandidateContractError("Published timestamp must be timezone-aware")
        if url in seen:
            continue
        seen.add(url)
        headline = item.headline.strip()[:MAX_HEADLINE_CHARS]
        if not headline:
            continue
        summary = item.summary.strip()[:MAX_SUMMARY_CHARS] if item.summary else None
        candidates.append(
            NewsItemCandidate(
                source_id=source_id,
                canonical_url=url,
                headline=headline,
                summary=summary or None,
                language=language,
                published_at=item.published_at,
                constituency_id=constituency_id,
                area_id=area_id,
                captured_by_id=captured_by_id,
            )
        )
    return tuple(candidates)
