"""Queue-neutral async worker orchestration for RSS ingestion.

This module deliberately defines an adapter boundary only. It does not choose a
queue, database schema, persistence strategy, or start a background service.
The adapter must implement claims/transitions atomically and fence writes by
job_id, worker_id and lease_generation.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.services.news_fetch_security import FeedTargetSecurityError
from app.services.news_fetcher import RSSFeedFetcher, RSSFetchError
from app.services.news_ingestion_contracts import FeedFetchContractError, NewsIngestionPermanentError
from app.services.news_ingestion_candidates import (
    NewsCandidateContractError,
    NewsItemCandidate,
    build_news_item_candidates,
)
from app.services.news_ingestion_pipeline import RSSIngestionPreview, fetch_and_parse_feed
from app.services.rss_ingestion import FeedParseError


@dataclass(frozen=True)
class ClaimedNewsFeedJob:
    job_id: UUID
    source_id: UUID
    feed_url: str
    worker_id: str
    lease_generation: int
    constituency_id: UUID
    captured_by_id: UUID
    language: str
    area_id: UUID | None = None


class NewsIngestionJobStore(Protocol):
    """Persistence/queue adapter contract; every mutation must be atomic and fenced."""

    async def claim_next(self, worker_id: str, *, lease_seconds: int) -> ClaimedNewsFeedJob | None: ...
    async def heartbeat(self, job: ClaimedNewsFeedJob, *, lease_seconds: int) -> bool: ...
    async def complete(
        self, job: ClaimedNewsFeedJob, result: RSSIngestionPreview,
        candidates: tuple[NewsItemCandidate, ...],
    ) -> bool:
        """Atomically persist provenance/items and complete under the live lease."""
        ...
    async def fail(
        self, job: ClaimedNewsFeedJob, *, error_code: str,
        safe_message: str, retryable: bool,
    ) -> bool: ...


LEASE_SECONDS = 300
HEARTBEAT_SECONDS = 60


class NewsIngestionWorker:
    """Process at most one claimed feed job; never owns persistence implementation."""

    def __init__(
        self,
        store: NewsIngestionJobStore,
        *,
        fetcher: RSSFeedFetcher | None = None,
        worker_id: str,
    ) -> None:
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 100:
            raise ValueError("worker_id must be non-empty and at most 100 characters")
        self._store = store
        self._fetcher = fetcher
        self._worker_id = worker_id

    async def process_one(self) -> bool:
        job = await self._store.claim_next(self._worker_id, lease_seconds=LEASE_SECONDS)
        if job is None:
            return False
        if (
            job.worker_id != self._worker_id
            or isinstance(job.lease_generation, bool)
            or not isinstance(job.lease_generation, int)
            or job.lease_generation < 1
            or not isinstance(job.job_id, UUID)
            or not isinstance(job.source_id, UUID)
            or not isinstance(job.constituency_id, UUID)
            or not isinstance(job.captured_by_id, UUID)
            or (job.area_id is not None and not isinstance(job.area_id, UUID))
            or not isinstance(job.language, str)
            or job.language not in {"mr", "hi", "en", "unknown"}
            or not isinstance(job.feed_url, str)
            or not job.feed_url.strip()
        ):
            raise ValueError("Claim adapter returned an invalid or differently owned lease")

        lost_lease = asyncio.Event()
        stop_heartbeat = asyncio.Event()
        heartbeat_task = asyncio.create_task(
            self._heartbeat_loop(job, stop_heartbeat, lost_lease)
        )
        try:
            preview = await fetch_and_parse_feed(job.feed_url, fetcher=self._fetcher)
            if lost_lease.is_set():
                return False
            candidates = build_news_item_candidates(
                preview,
                source_id=job.source_id,
                constituency_id=job.constituency_id,
                captured_by_id=job.captured_by_id,
                language=job.language,
                area_id=job.area_id,
            )
            if lost_lease.is_set():
                return False
            completed = await self._store.complete(job, preview, candidates)
            return bool(completed)
        except NewsCandidateContractError:
            if not lost_lease.is_set():
                await self._store.fail(
                    job,
                    error_code="NEWS_INGESTION_CANDIDATE_INVALID",
                    safe_message="The feed produced an item that failed the News Monitoring storage contract.",
                    retryable=False,
                )
            return False
        except NewsIngestionPermanentError:
            if not lost_lease.is_set():
                await self._store.fail(
                    job,
                    error_code="NEWS_INGESTION_CONTEXT_INVALID",
                    safe_message="The approved source, actor, or geographic scope is no longer valid.",
                    retryable=False,
                )
            return False
        except (FeedTargetSecurityError, FeedParseError, FeedFetchContractError) as exc:
            if not lost_lease.is_set():
                await self._store.fail(
                    job,
                    error_code=self._safe_error_code(exc),
                    safe_message="Feed failed a permanent URL, response-contract, or XML validation check.",
                    retryable=False,
                )
            return False
        except RSSFetchError as exc:
            if not lost_lease.is_set():
                await self._store.fail(
                    job,
                    error_code=self._safe_error_code(exc),
                    safe_message="The feed could not be fetched within the permitted transport policy.",
                    retryable=True,
                )
            return False
        except Exception:
            if not lost_lease.is_set():
                await self._store.fail(
                    job,
                    error_code="NEWS_INGESTION_UNEXPECTED",
                    safe_message="An unexpected ingestion processing error occurred.",
                    retryable=True,
                )
            return False
        finally:
            stop_heartbeat.set()
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass

    async def _heartbeat_loop(
        self,
        job: ClaimedNewsFeedJob,
        stop: asyncio.Event,
        lost: asyncio.Event,
    ) -> None:
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=HEARTBEAT_SECONDS)
                return
            except asyncio.TimeoutError:
                pass
            try:
                renewed = await self._store.heartbeat(job, lease_seconds=LEASE_SECONDS)
            except Exception:
                lost.set()
                return
            if not renewed:
                lost.set()
                return

    @staticmethod
    def _safe_error_code(error: Exception) -> str:
        if isinstance(error, FeedTargetSecurityError):
            return "NEWS_FEED_TARGET_BLOCKED"
        if isinstance(error, FeedParseError):
            return "NEWS_FEED_PARSE_REJECTED"
        if isinstance(error, FeedFetchContractError):
            return "NEWS_FEED_RESPONSE_INVALID"
        if isinstance(error, RSSFetchError):
            return "NEWS_FEED_FETCH_FAILED"
        return "NEWS_INGESTION_FAILED"
