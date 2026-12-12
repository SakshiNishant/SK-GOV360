"""Pure contracts for a future, security-reviewed RSS/Atom fetch adapter.

This module performs no network access or persistence. In particular, URL
canonicalization here is not an SSRF defense; the eventual transport must pin
and validate resolved addresses at connection time and revalidate redirects.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib

from app.services.news_monitoring import canonicalize_url
from app.services.rss_ingestion import MAX_FEED_BYTES

ALLOWED_FEED_CONTENT_TYPES = frozenset({
    "application/atom+xml",
    "application/rss+xml",
    "application/xml",
    "text/xml",
})
MAX_REDIRECTS = 3
MAX_VALIDATOR_CHARS = 1024


class FeedFetchContractError(ValueError):
    """A fetch result violates the bounded ingestion contract."""


@dataclass(frozen=True)
class FeedFetchEnvelope:
    requested_url: str
    final_url: str
    status_code: int
    content_type: str
    body: bytes
    fetched_at: datetime
    redirect_count: int = 0
    etag: str | None = None
    last_modified: str | None = None

    def __post_init__(self) -> None:
        try:
            requested = canonicalize_url(self.requested_url)
            final = canonicalize_url(self.final_url)
        except Exception as exc:
            raise FeedFetchContractError("Fetch URLs must be valid HTTP or HTTPS URLs") from exc

        if requested != self.requested_url or final != self.final_url:
            raise FeedFetchContractError("Fetch URLs must already be canonicalized")
        if isinstance(self.status_code, bool) or self.status_code != 200:
            raise FeedFetchContractError("Only successful HTTP 200 feed responses are accepted")
        if not isinstance(self.content_type, str):
            raise FeedFetchContractError("A feed content type is required")
        media_type = self.content_type.split(";", 1)[0].strip().lower()
        if media_type not in ALLOWED_FEED_CONTENT_TYPES:
            raise FeedFetchContractError("Unsupported feed content type")
        if not isinstance(self.body, bytes) or not self.body:
            raise FeedFetchContractError("Feed response body must be non-empty bytes")
        if len(self.body) > MAX_FEED_BYTES:
            raise FeedFetchContractError("Feed response exceeds the maximum allowed size")
        if (
            isinstance(self.redirect_count, bool)
            or not isinstance(self.redirect_count, int)
            or not 0 <= self.redirect_count <= MAX_REDIRECTS
        ):
            raise FeedFetchContractError("Redirect count is outside the permitted range")
        if not isinstance(self.fetched_at, datetime) or self.fetched_at.tzinfo is None:
            raise FeedFetchContractError("Fetch timestamp must be timezone-aware")
        for name, value in (("ETag", self.etag), ("Last-Modified", self.last_modified)):
            if value is not None and (
                not isinstance(value, str)
                or len(value) > MAX_VALIDATOR_CHARS
                or "\r" in value
                or "\n" in value
            ):
                raise FeedFetchContractError(f"Invalid {name} validator")

        object.__setattr__(self, "fetched_at", self.fetched_at.astimezone(timezone.utc))


def news_item_idempotency_key(canonical_item_url: str) -> str:
    """Return a deterministic key aligned with the current global URL uniqueness."""
    try:
        canonical = canonicalize_url(canonical_item_url)
    except Exception as exc:
        raise FeedFetchContractError("News item URL must be a valid HTTP or HTTPS URL") from exc
    if canonical != canonical_item_url:
        raise FeedFetchContractError("News item URL must already be canonicalized")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_fetch_provenance(envelope: FeedFetchEnvelope) -> dict[str, str | int]:
    """Build bounded provenance metadata; caller decides approved persistence."""
    if not isinstance(envelope, FeedFetchEnvelope):
        raise TypeError("A validated FeedFetchEnvelope is required")
    result: dict[str, str | int] = {
        "requested_url": envelope.requested_url,
        "final_url": envelope.final_url,
        "fetched_at": envelope.fetched_at.isoformat(),
        "status_code": envelope.status_code,
        "content_type": envelope.content_type.split(";", 1)[0].strip().lower(),
        "redirect_count": envelope.redirect_count,
    }
    if envelope.etag is not None:
        result["etag"] = envelope.etag
    if envelope.last_modified is not None:
        result["last_modified"] = envelope.last_modified
    return result


class NewsIngestionPermanentError(RuntimeError):
    """Persisted source, actor or geographic context cannot be used safely."""
