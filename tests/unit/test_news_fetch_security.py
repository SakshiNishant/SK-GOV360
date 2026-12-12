from app.services.news_fetch_security import (
    FeedTargetSecurityError,
    validate_feed_target,
)


def test_accepts_only_public_resolved_addresses_and_returns_pin_candidates():
    target = validate_feed_target(
        "https://feeds.example.org/rss",
        ["8.8.8.8", "2001:4860:4860::8888", "8.8.8.8"],
    )
    assert target.hostname == "feeds.example.org"
    assert target.port == 443
    assert target.addresses == ("8.8.8.8", "2001:4860:4860::8888")


def test_rejects_private_and_special_use_addresses():
    for address in (
        "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1",
        "169.254.169.254", "::1", "fc00::1", "fe80::1",
        "224.0.0.1", "0.0.0.0", "192.0.2.1",
    ):
        try:
            validate_feed_target("https://feeds.example.org/rss", [address])
        except FeedTargetSecurityError:
            continue
        raise AssertionError(f"address should be rejected: {address}")


def test_rejects_empty_invalid_or_mixed_dns_answers():
    for addresses in ([], (), ["not-an-ip"], ["8.8.8.8", "127.0.0.1"]):
        try:
            validate_feed_target("https://feeds.example.org/rss", addresses)
        except FeedTargetSecurityError:
            continue
        raise AssertionError(f"DNS answer should be rejected: {addresses}")


def test_rejects_blocked_hosts_nonstandard_ports_and_noncanonical_urls():
    invalid = (
        ("http://localhost/rss", ["8.8.8.8"]),
        ("http://metadata.google.internal/feed", ["8.8.8.8"]),
        ("https://feeds.example.org:8443/rss", ["8.8.8.8"]),
        ("https://feeds.example.org/rss#fragment", ["8.8.8.8"]),
        ("https://user:pass@feeds.example.org/rss", ["8.8.8.8"]),
    )
    for url, addresses in invalid:
        try:
            validate_feed_target(url, addresses)
        except FeedTargetSecurityError:
            continue
        raise AssertionError(f"target should be rejected: {url}")
