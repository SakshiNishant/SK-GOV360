from datetime import timezone
from urllib.parse import urlparse

import httpx2
import pytest

from app.services.news_fetch_security import FeedTargetSecurityError
from app.services.news_fetcher import RSSFeedFetcher, RSSFetchError, resolve_public_feed_target


@pytest.mark.anyio
async def test_resolve_public_feed_target_rejects_non_public_dns(monkeypatch):
    async def fake_getaddrinfo(*args, **kwargs):
        return [(2, 1, 6, "", ("127.0.0.1", 443))]
    monkeypatch.setattr("app.services.news_fetcher.anyio.getaddrinfo", fake_getaddrinfo)
    with pytest.raises(FeedTargetSecurityError):
        await resolve_public_feed_target("https://feeds.example.org/rss")


@pytest.mark.anyio
async def test_fetcher_bounds_response_and_returns_provenance():
    async def handler(request):
        assert request.headers["user-agent"].startswith("SK-GOV360-NewsMonitor/")
        return httpx2.Response(
            200,
            headers={"content-type": "application/rss+xml; charset=utf-8", "etag": '"v1"'},
            content=b"<rss><channel><item><title>News</title></item></channel></rss>",
        )

    async def fake_resolve(url):
        from app.services.news_fetch_security import ValidatedFeedTarget
        parsed = urlparse(url)
        return ValidatedFeedTarget(url, parsed.hostname, parsed.port or 443, ("8.8.8.8",))

    import app.services.news_fetcher as module
    original = module.resolve_public_feed_target
    module.resolve_public_feed_target = fake_resolve
    try:
        fetcher = RSSFeedFetcher(transport=httpx2.MockTransport(handler))
        result = await fetcher.fetch("https://feeds.example.org/rss")
    finally:
        module.resolve_public_feed_target = original

    assert result.status_code == 200
    assert result.requested_url == result.final_url
    assert result.body.startswith(b"<rss")
    assert result.etag == '"v1"'
    assert result.fetched_at.tzinfo == timezone.utc


@pytest.mark.anyio
async def test_fetcher_revalidates_redirects_and_caps_hops():
    calls = []
    async def handler(request):
        calls.append(str(request.url))
        return httpx2.Response(302, headers={"location": "/next"})

    async def fake_resolve(url):
        from app.services.news_fetch_security import ValidatedFeedTarget
        parsed = urlparse(url)
        return ValidatedFeedTarget(url, parsed.hostname, parsed.port or 443, ("8.8.8.8",))

    import app.services.news_fetcher as module
    original = module.resolve_public_feed_target
    module.resolve_public_feed_target = fake_resolve
    try:
        fetcher = RSSFeedFetcher(transport=httpx2.MockTransport(handler))
        with pytest.raises(RSSFetchError, match="redirect"):
            await fetcher.fetch("https://feeds.example.org/rss")
    finally:
        module.resolve_public_feed_target = original
    assert len(calls) == 4


@pytest.mark.anyio
async def test_fetcher_rejects_oversized_declared_response():
    async def handler(request):
        return httpx2.Response(
            200,
            headers={"content-type": "application/rss+xml", "content-length": str(3 * 1024 * 1024)},
            content=b"<rss/>",
        )

    async def fake_resolve(url):
        from app.services.news_fetch_security import ValidatedFeedTarget
        parsed = urlparse(url)
        return ValidatedFeedTarget(url, parsed.hostname, parsed.port or 443, ("8.8.8.8",))

    import app.services.news_fetcher as module
    original = module.resolve_public_feed_target
    module.resolve_public_feed_target = fake_resolve
    try:
        fetcher = RSSFeedFetcher(transport=httpx2.MockTransport(handler))
        with pytest.raises(RSSFetchError, match="size"):
            await fetcher.fetch("https://feeds.example.org/rss")
    finally:
        module.resolve_public_feed_target = original


@pytest.mark.anyio
async def test_pinned_backend_connects_to_validated_literal_ip(monkeypatch):
    from app.services.news_fetcher import PinnedAsyncNetworkBackend

    connected = []

    class FakeTCP:
        async def connect_tcp(self, host, port, **kwargs):
            connected.append((host, port))
            return object()

    async def fake_getaddrinfo(*args, **kwargs):
        return [
            (2, 1, 6, "", ("8.8.8.8", 443)),
            (10, 1, 6, "", ("2001:4860:4860::8888", 443, 0, 0)),
        ]

    monkeypatch.setattr("app.services.news_fetcher.anyio.getaddrinfo", fake_getaddrinfo)
    backend = PinnedAsyncNetworkBackend()
    backend._tcp = FakeTCP()

    await backend.connect_tcp("feeds.example.org", 443)

    assert connected
    assert connected[0][0] in {"8.8.8.8", "2001:4860:4860::8888"}
    assert connected[0][1] == 443
    assert connected[0][0] != "feeds.example.org"


@pytest.mark.anyio
async def test_pinned_backend_rejects_mixed_public_and_private_dns_before_connect(monkeypatch):
    from app.services.news_fetcher import PinnedAsyncNetworkBackend
    import httpcore2

    connected = []

    class FakeTCP:
        async def connect_tcp(self, host, port, **kwargs):
            connected.append((host, port))
            return object()

    async def fake_getaddrinfo(*args, **kwargs):
        return [
            (2, 1, 6, "", ("8.8.8.8", 443)),
            (2, 1, 6, "", ("127.0.0.1", 443)),
        ]

    monkeypatch.setattr("app.services.news_fetcher.anyio.getaddrinfo", fake_getaddrinfo)
    backend = PinnedAsyncNetworkBackend()
    backend._tcp = FakeTCP()

    with pytest.raises(httpcore2.ConnectError):
        await backend.connect_tcp("feeds.example.org", 443)

    assert connected == []

@pytest.mark.anyio
async def test_fetcher_enforces_total_wall_clock_deadline(monkeypatch):
    import anyio
    import app.services.news_fetcher as module

    async def slow_resolve(url):
        await anyio.sleep(module.TOTAL_TIMEOUT + 0.1)

    monkeypatch.setattr(module, "resolve_public_feed_target", slow_resolve)
    fetcher = RSSFeedFetcher(transport=httpx2.MockTransport(lambda request: httpx2.Response(200)))
    with pytest.raises(RSSFetchError, match="total time limit"):
        await fetcher.fetch("https://feeds.example.org/rss")