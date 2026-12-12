"""Database-free contract checks for the PostgreSQL ingestion adapter."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.repositories.news_ingestion import PostgresNewsIngestionStore
from app.services.news_ingestion_candidates import NewsItemCandidate
from app.services.news_ingestion_pipeline import RSSIngestionPreview
from app.services.news_ingestion_worker import ClaimedNewsFeedJob


def make_job():
    return ClaimedNewsFeedJob(
        job_id=uuid4(),
        source_id=uuid4(),
        feed_url="https://feeds.example.org/rss.xml",
        worker_id="unit-worker",
        lease_generation=1,
        constituency_id=uuid4(),
        captured_by_id=uuid4(),
        language="mr",
    )


def make_preview(url):
    return RSSIngestionPreview(
        requested_url=url,
        final_url=url,
        items=(),
        provenance={
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "status_code": 200,
            "content_type": "application/rss+xml",
            "redirect_count": 0,
        },
    )


@pytest.mark.anyio
async def test_store_complete_accepts_only_candidate_tuple_derived_from_claimed_context(monkeypatch):
    job = make_job()
    monkeypatch.setattr(
        PostgresNewsIngestionStore,
        "_complete_sync",
        staticmethod(lambda claimed, preview, candidates: True),
    )
    store = PostgresNewsIngestionStore()
    assert await store.complete(job, make_preview(job.feed_url), ()) is True


@pytest.mark.anyio
async def test_store_complete_rejects_preview_for_a_different_feed_url(monkeypatch):
    job = make_job()
    monkeypatch.setattr(
        PostgresNewsIngestionStore,
        "_complete_sync",
        staticmethod(lambda *args: pytest.fail("database adapter must not be called")),
    )
    with pytest.raises(Exception, match="does not match"):
        await PostgresNewsIngestionStore().complete(
            job, make_preview("https://other.example.org/rss.xml"), ()
        )


@pytest.mark.anyio
async def test_store_complete_rejects_candidate_tuple_not_matching_preview(monkeypatch):
    job = make_job()
    forged = NewsItemCandidate(
        source_id=job.source_id,
        canonical_url="https://articles.example.org/forged",
        headline="Forged",
        summary=None,
        language=job.language,
        published_at=None,
        constituency_id=job.constituency_id,
        area_id=None,
        captured_by_id=job.captured_by_id,
    )
    monkeypatch.setattr(
        PostgresNewsIngestionStore,
        "_complete_sync",
        staticmethod(lambda *args: pytest.fail("database adapter must not be called")),
    )
    with pytest.raises(Exception, match="do not match"):
        await PostgresNewsIngestionStore().complete(
            job, make_preview(job.feed_url), (forged,)
        )


@pytest.mark.anyio
async def test_store_heartbeat_rejects_invalid_lease_duration_before_database(monkeypatch):
    job = make_job()
    monkeypatch.setattr(
        PostgresNewsIngestionStore,
        "_heartbeat_sync",
        staticmethod(lambda *args: pytest.fail("database adapter must not be called")),
    )
    with pytest.raises(ValueError, match="lease_seconds"):
        await PostgresNewsIngestionStore().heartbeat(job, lease_seconds=0)
