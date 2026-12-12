"""Fail-closed SSRF target validation primitives for a future pinned RSS transport.

These checks validate a DNS snapshot only. They do NOT prevent DNS rebinding unless
the transport connects to one of the returned validated IP addresses directly and
preserves the original hostname for TLS SNI and HTTP Host. Every redirect must be
resolved and validated again. No network access occurs in this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
from urllib.parse import urlsplit

from app.services.news_monitoring import canonicalize_url


class FeedTargetSecurityError(ValueError):
    """A feed target violates the outbound-fetch security policy."""


ALLOWED_PORTS = frozenset({80, 443})
BLOCKED_HOSTS = frozenset({
    "localhost",
    "metadata.google.internal",
    "metadata",
})


@dataclass(frozen=True)
class ValidatedFeedTarget:
    canonical_url: str
    hostname: str
    port: int
    addresses: tuple[str, ...]


def validate_feed_target(url: str, resolved_addresses: list[str] | tuple[str, ...]) -> ValidatedFeedTarget:
    """Validate URL and every resolved A/AAAA address; caller must pin connection."""
    try:
        canonical = canonicalize_url(url)
        parsed = urlsplit(canonical)
        hostname = (parsed.hostname or "").rstrip(".").lower()
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except Exception as exc:
        raise FeedTargetSecurityError("Feed target URL is invalid") from exc

    if canonical != url:
        raise FeedTargetSecurityError("Feed target URL must be canonicalized")
    if not hostname or hostname in BLOCKED_HOSTS or hostname.endswith(".localhost"):
        raise FeedTargetSecurityError("Feed target hostname is blocked")
    if port not in ALLOWED_PORTS:
        raise FeedTargetSecurityError("Feed target port is not permitted")
    if not isinstance(resolved_addresses, (list, tuple)) or not resolved_addresses:
        raise FeedTargetSecurityError("At least one DNS address is required")

    accepted: list[str] = []
    for raw in resolved_addresses:
        if not isinstance(raw, str):
            raise FeedTargetSecurityError("DNS address must be text")
        try:
            address = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise FeedTargetSecurityError("DNS returned an invalid IP address") from exc
        if (
            not address.is_global
            or address.is_multicast
            or address.is_unspecified
            or address.is_loopback
            or address.is_link_local
            or address.is_private
            or address.is_reserved
        ):
            raise FeedTargetSecurityError("DNS resolved to a non-public IP address")
        normalized = str(address)
        if normalized not in accepted:
            accepted.append(normalized)

    return ValidatedFeedTarget(
        canonical_url=canonical,
        hostname=hostname,
        port=port,
        addresses=tuple(accepted),
    )
