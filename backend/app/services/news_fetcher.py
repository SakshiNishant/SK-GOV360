"""SSRF-resistant, DNS-pinned RSS/Atom HTTP transport and bounded fetcher.

Every new TCP connection resolves the origin hostname, validates ALL A/AAAA
answers, and connects directly to a validated numeric IP. TLS still receives
the original hostname for SNI/certificate verification through httpcore2's
origin handling. Redirects are manual and each hop is revalidated.
"""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import Iterable
from typing import Any
from urllib.parse import urljoin, urlsplit

import anyio
import httpcore2
import httpx2
from httpcore2._backends.anyio import AnyIOBackend
from httpx2._config import create_ssl_context
from httpx2._transports.default import AsyncResponseStream, map_httpcore_exceptions

from app.services.news_fetch_security import (
    FeedTargetSecurityError,
    ValidatedFeedTarget,
    validate_feed_target,
)
from app.services.news_ingestion_contracts import (
    FeedFetchEnvelope,
    FeedFetchContractError,
    MAX_REDIRECTS,
)
from app.services.news_monitoring import canonicalize_url
from app.services.rss_ingestion import MAX_FEED_BYTES


CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 10.0
WRITE_TIMEOUT = 5.0
POOL_TIMEOUT = 5.0
TOTAL_TIMEOUT = 20.0
MAX_REDIRECT_HOPS = MAX_REDIRECTS
USER_AGENT = "SK-GOV360-NewsMonitor/1.0 (+RSS feed reader)"
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class RSSFetchError(ValueError):
    """A feed could not be safely fetched or did not meet response limits."""


async def resolve_public_feed_target(url: str) -> ValidatedFeedTarget:
    """Resolve and validate every A/AAAA answer without opening a connection."""
    try:
        canonical = canonicalize_url(url)
        if canonical != url:
            raise FeedTargetSecurityError("Feed URL must already be canonicalized")
        parsed = urlsplit(canonical)
        hostname = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = await anyio.getaddrinfo(
            hostname, port, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM
        )
        addresses = [info[4][0] for info in infos]
        return validate_feed_target(canonical, addresses)
    except (FeedTargetSecurityError, RSSFetchError):
        raise
    except Exception as exc:
        raise RSSFetchError("Feed DNS resolution or URL validation failed") from exc


class PinnedAsyncNetworkBackend(httpcore2.AsyncNetworkBackend):
    """httpcore backend that never lets the OS resolve the origin during connect."""

    def __init__(self) -> None:
        self._tcp = AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore2.AsyncNetworkStream:
        if port not in (80, 443):
            raise httpcore2.ConnectError("Outbound feed port is blocked")
        try:
            host_text = host.decode("ascii") if isinstance(host, bytes) else str(host)
            ipaddress.ip_address(host_text)
            dns_host = host_text
        except ValueError:
            dns_host = host.decode("ascii") if isinstance(host, bytes) else str(host)

        try:
            infos = await anyio.getaddrinfo(
                dns_host, port, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM
            )
            addresses = [info[4][0] for info in infos]
            scheme = "https" if port == 443 else "http"
            authority_host = f"[{dns_host}]" if ":" in dns_host else dns_host
            target = validate_feed_target(
                f"{scheme}://{authority_host}/", addresses
            )
        except Exception as exc:
            raise httpcore2.ConnectError("Feed host did not resolve to public IPs") from exc

        last_error: Exception | None = None
        for address in target.addresses:
            try:
                # Connect to the literal validated IP; DNS is not consulted again.
                return await self._tcp.connect_tcp(
                    address,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:
                last_error = exc
        raise httpcore2.ConnectError("Could not connect to any validated feed IP") from last_error

    async def connect_unix_socket(self, path: str, timeout: float | None = None, socket_options=None):
        raise httpcore2.ConnectError("Unix sockets are not permitted for RSS fetching")

    async def sleep(self, seconds: float) -> None:
        await self._tcp.sleep(seconds)


class PinnedHTTPTransport(httpx2.AsyncBaseTransport):
    """HTTPX2 adapter backed by a DNS-pinning httpcore2 connection pool."""

    def __init__(self) -> None:
        ssl_context = create_ssl_context(verify=True, cert=None, trust_env=False)
        self._pool = httpcore2.AsyncConnectionPool(
            ssl_context=ssl_context,
            max_connections=4,
            max_keepalive_connections=2,
            keepalive_expiry=10.0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=PinnedAsyncNetworkBackend(),
        )

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        req = httpcore2.Request(
            method=request.method,
            url=httpcore2.URL(
                scheme=request.url.raw_scheme,
                host=request.url.raw_host,
                port=request.url.port,
                target=request.url.raw_path,
            ),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        with map_httpcore_exceptions():
            response = await self._pool.handle_async_request(req)
        return httpx2.Response(
            status_code=response.status,
            headers=response.headers,
            stream=AsyncResponseStream(response.stream),
            extensions=response.extensions,
        )

    async def aclose(self) -> None:
        await self._pool.aclose()


class RSSFeedFetcher:
    """Fetch a bounded RSS/Atom document; no persistence or scheduling."""

    def __init__(self, *, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def fetch(self, url: str) -> FeedFetchEnvelope:
        """Fetch with a hard wall-clock deadline across DNS, redirects and body reads."""
        try:
            with anyio.fail_after(TOTAL_TIMEOUT):
                return await self._fetch_with_deadline(url)
        except TimeoutError as exc:
            raise RSSFetchError("RSS feed request exceeded the total time limit") from exc

    async def _fetch_with_deadline(self, url: str) -> FeedFetchEnvelope:
        try:
            requested_url = canonicalize_url(url)
            if requested_url != url:
                raise RSSFetchError("Feed URL must already be canonicalized")
            await resolve_public_feed_target(requested_url)
        except (FeedTargetSecurityError, FeedFetchContractError, RSSFetchError):
            raise
        except Exception as exc:
            raise RSSFetchError("Feed URL is invalid") from exc

        timeout = httpx2.Timeout(
            connect=CONNECT_TIMEOUT,
            read=READ_TIMEOUT,
            write=WRITE_TIMEOUT,
            pool=POOL_TIMEOUT,
        )
        limits = httpx2.Limits(max_connections=4, max_keepalive_connections=2, keepalive_expiry=10)
        kwargs: dict[str, Any] = {
            "timeout": timeout,
            "limits": limits,
            "follow_redirects": False,
            "trust_env": False,
            "headers": {
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
                "Accept-Encoding": "identity",
                "Connection": "keep-alive",
            },
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        else:
            kwargs["transport"] = PinnedHTTPTransport()

        current_url = requested_url
        redirect_count = 0
        async with httpx2.AsyncClient(**kwargs) as client:
            while True:
                await resolve_public_feed_target(current_url)
                try:
                    async with client.stream("GET", current_url) as response:
                        if response.status_code in REDIRECT_STATUSES:
                            location = response.headers.get("location")
                            if not location or redirect_count >= MAX_REDIRECT_HOPS:
                                raise RSSFetchError("Feed redirect is missing or exceeds the permitted limit")
                            next_url = canonicalize_url(urljoin(current_url, location))
                            old_scheme = urlsplit(current_url).scheme
                            new_scheme = urlsplit(next_url).scheme
                            if old_scheme == "https" and new_scheme != "https":
                                raise RSSFetchError("HTTPS-to-HTTP feed redirects are blocked")
                            await resolve_public_feed_target(next_url)
                            redirect_count += 1
                            current_url = next_url
                            continue

                        if response.status_code != 200:
                            raise RSSFetchError("Feed server returned an unsuccessful HTTP status")
                        content_type = response.headers.get("content-type", "")
                        media_type = content_type.split(";", 1)[0].strip().lower()
                        if media_type not in {
                            "application/rss+xml", "application/atom+xml",
                            "application/xml", "text/xml",
                        }:
                            raise RSSFetchError("Feed server returned an unsupported content type")
                        declared = response.headers.get("content-length")
                        if declared is not None:
                            try:
                                declared_size = int(declared)
                            except ValueError as exc:
                                raise RSSFetchError("Feed response has an invalid content length") from exc
                            if declared_size < 0 or declared_size > MAX_FEED_BYTES:
                                raise RSSFetchError("Feed response exceeds the maximum allowed size")

                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            if len(body) + len(chunk) > MAX_FEED_BYTES:
                                raise RSSFetchError("Feed response exceeds the maximum allowed size")
                            body.extend(chunk)
                        if not body:
                            raise RSSFetchError("Feed response body is empty")
                        import datetime
                        return FeedFetchEnvelope(
                            requested_url=requested_url,
                            final_url=current_url,
                            status_code=200,
                            content_type=content_type,
                            body=bytes(body),
                            fetched_at=datetime.datetime.now(datetime.timezone.utc),
                            redirect_count=redirect_count,
                            etag=response.headers.get("etag"),
                            last_modified=response.headers.get("last-modified"),
                        )
                except (RSSFetchError, FeedTargetSecurityError):
                    raise
                except Exception as exc:
                    raise RSSFetchError("Safe RSS feed request failed") from exc
