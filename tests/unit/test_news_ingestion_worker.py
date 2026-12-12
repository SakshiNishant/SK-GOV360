import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.services.news_fetcher import RSSFetchError
from app.services.news_ingestion_candidates import NewsItemCandidate
from app.services.news_ingestion_contracts import FeedFetchEnvelope
from app.services.news_ingestion_worker import (
    ClaimedNewsFeedJob,
    NewsIngestionWorker,
)


class FakeStore:
    def __init__(self, job=None, *, heartbeat_result=True, complete_result=True):
        self.job = job
        self.heartbeat_result = heartbeat_result
        self.complete_result = complete_result
        self.claims = []
        self.heartbeats = []
        self.completions = []
        self.failures = []

    async def claim_next(self, worker_id, *, lease_seconds):
        self.claims.append((worker_id, lease_seconds))
        return self.job

    async def heartbeat(self, job, *, lease_seconds):
        self.heartbeats.append((job, lease_seconds))
        return self.heartbeat_result

    async def complete(self, job, result, candidates):
        self.completions.append((job, result, candidates))
        return self.complete_result

    async def fail(self, job, *, error_code, safe_message, retryable):
        self.failures.append((job, error_code, safe_message, retryable))
        return True


class FakeFetcher:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    async def fetch(self, url):
        if self.error:
            raise self.error
        return self.result


def make_job():
    return ClaimedNewsFeedJob(
        job_id=uuid4(), source_id=uuid4(),
        feed_url="https://feeds.example.org/rss",
        worker_id="worker-1", lease_generation=1,
        constituency_id=uuid4(), captured_by_id=uuid4(), language="mr",
    )


def make_envelope():
    return FeedFetchEnvelope(
        requested_url="https://feeds.example.org/rss",
        final_url="https://feeds.example.org/rss",
        status_code=200,
        content_type="application/rss+xml",
        body=(
            b"<rss><channel><item><title>News</title>"
            b"<link>https://news.example.org/a</link></item></channel></rss>"
        ),
        fetched_at=datetime(2026, 12, 11, tzinfo=timezone.utc),
    )


@pytest.mark.anyio
async def test_worker_claims_processes_and_completes_one_job():
    store = FakeStore(make_job())
    worker = NewsIngestionWorker(store, fetcher=FakeFetcher(make_envelope()), worker_id="worker-1")
    assert await worker.process_one() is True
    assert store.claims == [("worker-1", 300)]
    assert len(store.completions) == 1
    assert store.completions[0][1].items[0].headline == "News"
    assert len(store.completions[0][2]) == 1
    assert isinstance(store.completions[0][2][0], NewsItemCandidate)
    assert store.completions[0][2][0].captured_by_id == store.job.captured_by_id
    assert store.failures == []


@pytest.mark.anyio
async def test_worker_returns_false_when_no_job_is_available():
    store = FakeStore()
    worker = NewsIngestionWorker(store, worker_id="worker-1")
    assert await worker.process_one() is False
    assert store.completions == []


@pytest.mark.anyio
async def test_worker_marks_fetch_failures_retryable_without_leaking_exception_text():
    store = FakeStore(make_job())
    worker = NewsIngestionWorker(
        store, fetcher=FakeFetcher(error=RSSFetchError("secret query token")),
        worker_id="worker-1",
    )
    assert await worker.process_one() is False
    assert store.failures[0][1:] == (
        "NEWS_FEED_FETCH_FAILED",
        "The feed could not be fetched within the permitted transport policy.",
        True,
    )
    assert "secret" not in store.failures[0][2]


@pytest.mark.anyio
async def test_worker_marks_invalid_xml_permanent():
    from app.services.rss_ingestion import FeedParseError
    store = FakeStore(make_job())
    worker = NewsIngestionWorker(
        store, fetcher=FakeFetcher(error=FeedParseError("bad xml details")),
        worker_id="worker-1",
    )
    assert await worker.process_one() is False
    assert store.failures[0][1] == "NEWS_FEED_PARSE_REJECTED"
    assert store.failures[0][3] is False


@pytest.mark.anyio
async def test_worker_does_not_complete_after_lease_is_lost(monkeypatch):
    import app.services.news_ingestion_worker as worker_module

    monkeypatch.setattr(worker_module, "HEARTBEAT_SECONDS", 0.01)
    store = FakeStore(make_job(), heartbeat_result=False)
    entered = asyncio.Event()
    release = asyncio.Event()

    class SlowFetcher:
        async def fetch(self, url):
            entered.set()
            await release.wait()
            return make_envelope()

    worker = NewsIngestionWorker(store, fetcher=SlowFetcher(), worker_id="worker-1")
    task = asyncio.create_task(worker.process_one())
    await entered.wait()
    await asyncio.sleep(0.04)
    release.set()
    assert await task is False
    assert store.completions == []
    assert store.heartbeats


def test_worker_rejects_invalid_worker_id():
    with pytest.raises(ValueError):
        NewsIngestionWorker(FakeStore(), worker_id=" ")


@pytest.mark.anyio
async def test_worker_rejects_claim_returned_for_different_worker():
    store = FakeStore(make_job())
    store.job = ClaimedNewsFeedJob(
        job_id=store.job.job_id, source_id=store.job.source_id,
        feed_url=store.job.feed_url, worker_id="other-worker",
        lease_generation=store.job.lease_generation,
        constituency_id=store.job.constituency_id,
        captured_by_id=store.job.captured_by_id, language=store.job.language,
        area_id=store.job.area_id,
    )
    worker = NewsIngestionWorker(store, worker_id="worker-1")
    with pytest.raises(ValueError, match="differently owned"):
        await worker.process_one()


@pytest.mark.anyio
async def test_worker_rejects_invalid_lease_generation():
    store = FakeStore(make_job())
    store.job = ClaimedNewsFeedJob(
        job_id=store.job.job_id, source_id=store.job.source_id,
        feed_url=store.job.feed_url, worker_id="worker-1",
        lease_generation=True, constituency_id=store.job.constituency_id,
        captured_by_id=store.job.captured_by_id,
        language=store.job.language, area_id=store.job.area_id,
    )
    worker = NewsIngestionWorker(store, worker_id="worker-1")
    with pytest.raises(ValueError, match="differently owned"):
        await worker.process_one()


@pytest.mark.anyio
async def test_worker_rejects_invalid_trusted_job_language_before_fetch():
    store = FakeStore(make_job())
    store.job = ClaimedNewsFeedJob(
        job_id=store.job.job_id,
        source_id=store.job.source_id,
        feed_url=store.job.feed_url,
        worker_id="worker-1",
        lease_generation=1,
        constituency_id=store.job.constituency_id,
        captured_by_id=store.job.captured_by_id,
        language=[],  # type: ignore[arg-type]
    )
    worker = NewsIngestionWorker(store, worker_id="worker-1")
    with pytest.raises(ValueError, match="invalid or differently owned"):
        await worker.process_one()


@pytest.mark.anyio
async def test_worker_marks_invalid_candidate_contract_permanent(monkeypatch):
    import app.services.news_ingestion_worker as worker_module

    store = FakeStore(make_job())
    def reject_candidates(*args, **kwargs):
        raise worker_module.NewsCandidateContractError("unsafe candidate details")

    monkeypatch.setattr(worker_module, "build_news_item_candidates", reject_candidates)
    worker = NewsIngestionWorker(store, fetcher=FakeFetcher(make_envelope()), worker_id="worker-1")
    assert await worker.process_one() is False
    assert store.completions == []
    assert store.failures[0][1] == "NEWS_INGESTION_CANDIDATE_INVALID"
    assert store.failures[0][3] is False


@pytest.mark.anyio
async def test_worker_propagates_cancellation_without_marking_job_failed():
    store = FakeStore(make_job())
    entered = asyncio.Event()
    release = asyncio.Event()

    class BlockingFetcher:
        async def fetch(self, url):
            entered.set()
            await release.wait()
            return make_envelope()

    worker = NewsIngestionWorker(
        store, fetcher=BlockingFetcher(), worker_id="worker-1"
    )
    task = asyncio.create_task(worker.process_one())
    await asyncio.wait_for(entered.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert store.completions == []
    assert store.failures == []


@pytest.mark.anyio
async def test_worker_marks_persisted_context_failure_permanent(monkeypatch):
    from app.services.news_ingestion_contracts import NewsIngestionPermanentError

    class InvalidContextStore(FakeStore):
        async def complete(self, job, result, candidates):
            raise NewsIngestionPermanentError("private database detail")

    store = InvalidContextStore(make_job())
    worker = NewsIngestionWorker(
        store, fetcher=FakeFetcher(make_envelope()), worker_id="worker-1"
    )
    assert await worker.process_one() is False
    assert store.completions == []
    assert store.failures[0][1] == "NEWS_INGESTION_CONTEXT_INVALID"
    assert store.failures[0][3] is False
    assert "private" not in store.failures[0][2]
