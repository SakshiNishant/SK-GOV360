"""Real PostgreSQL concurrency and transaction tests for RSS ingestion.

Opt in only after applying the reviewed migration to sk_gov360_test:
SK_GOV360_RUN_NEWS_INGESTION_PG_TESTS=1
The shared postgres_engine fixture hard-blocks the main database. Tests never
create schemas or apply migrations automatically.
"""
import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import sessionmaker

from app.models import Constituency, ConstituencyArea, NewsItem, NewsSource, User
from app.models.news_ingestion import NewsFetchAttempt, NewsIngestionJob, NewsItemObservation
from app.repositories.news_ingestion import PostgresNewsIngestionStore
from app.services.news_ingestion_candidates import NewsItemCandidate
from app.services.news_ingestion_pipeline import RSSIngestionPreview
from app.services.rss_ingestion import ParsedFeedItem

pytestmark = pytest.mark.skipif(
    os.getenv("SK_GOV360_RUN_NEWS_INGESTION_PG_TESTS") != "1",
    reason="Set SK_GOV360_RUN_NEWS_INGESTION_PG_TESTS=1 after isolated DB migration.",
)


@pytest.fixture
def news_pg(postgres_engine, monkeypatch):
    with postgres_engine.connect() as connection:
        actual = connection.execute(text("SELECT current_database()")).scalar_one()
        if actual != "sk_gov360_test":
            raise RuntimeError(f"Unsafe News ingestion PostgreSQL test target: {actual}")
        present = connection.execute(
            text("SELECT to_regclass('research.news_ingestion_jobs') IS NOT NULL")
        ).scalar_one()
        if not present:
            pytest.skip("Apply reviewed News ingestion migration to isolated test DB first.")

    factory = sessionmaker(bind=postgres_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.repositories.news_ingestion.create_worker_session", factory)
    db = factory()
    # The disposable test database intentionally retains audit-linked rows.
    # Finalize any unfinished jobs from earlier runs so claim_next and
    # recover_expired cannot consume stale fixtures from another test.
    db.execute(
        update(NewsIngestionJob)
        .where(NewsIngestionJob.status.in_(("queued", "processing")))
        .values(
            status="cancelled",
            completed_at=func.clock_timestamp(),
            worker_id=None,
            lease_expires_at=None,
            heartbeat_at=None,
            next_retry_at=None,
            error_code="TEST_FIXTURE_RESET",
            error_message="Unfinished job reset at isolated test fixture setup.",
        )
    )
    db.commit()
    suffix = uuid4().hex[:12]
    users = [
        User(full_name=f"RSS test {suffix}", username=f"rss_test_{suffix}_{i}",
             password_hash="not-a-real-password-hash", is_active=True)
        for i in range(2)
    ]
    db.add_all(users)
    db.flush()
    constituency = Constituency(
        name=f"RSS test constituency {suffix}", code=f"RSS-{suffix}",
        district="Nashik", state="Maharashtra", created_by=users[0].id,
        is_active=True,
    )
    db.add(constituency)
    db.flush()
    area = ConstituencyArea(
        constituency_id=constituency.id,
        name=f"RSS test area {suffix}",
        code=f"AREA-{suffix}",
        area_type="village",
        created_by=users[0].id,
        is_active=True,
    )
    db.add(area)
    db.flush()
    source = NewsSource(
        source_type="digital_news", name=f"RSS source {suffix}",
        canonical_url=f"https://feeds.example.org/{suffix}.xml",
        language="mr", is_active=True, created_by_id=users[0].id,
    )
    source_two = NewsSource(
        source_type="newspaper", name=f"RSS source two {suffix}",
        canonical_url=f"https://feeds-two.example.org/{suffix}.xml",
        language="mr", is_active=True, created_by_id=users[0].id,
    )
    db.add_all([source, source_two])
    db.commit()
    context = {
        "factory": factory, "store": PostgresNewsIngestionStore(),
        "users": users, "constituency": constituency, "area": area,
        "sources": [source, source_two], "jobs": [],
    }
    try:
        yield context
    finally:
        # The app role intentionally has no DELETE on audit/source tables.
        # Keep uniquely prefixed rows in this disposable isolated test DB;
        # never weaken production grants merely to clean integration fixtures.
        db.close()



async def enqueue_and_claim(ctx, source_index=0, worker="pg-worker", area_id=None):
    job_id = await ctx["store"].enqueue(
        source_id=ctx["sources"][source_index].id,
        requested_by_id=ctx["users"][0].id,
        captured_by_id=ctx["users"][1].id,
        constituency_id=ctx["constituency"].id,
        area_id=area_id,
        max_attempts=3,
    )
    ctx["jobs"].append(job_id)
    return await ctx["store"].claim_next(worker, lease_seconds=300)


def preview(job=None, article=None):
    feed_url = job.feed_url if job is not None else "https://feeds.example.org/feed.xml"
    items = () if article is None else (ParsedFeedItem(
        canonical_url=article.canonical_url,
        headline=article.headline,
        summary=article.summary,
        published_at=article.published_at,
    ),)
    return RSSIngestionPreview(
        requested_url=feed_url,
        final_url=feed_url,
        items=items,
        provenance={
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "status_code": 200, "content_type": "application/rss+xml",
            "redirect_count": 0,
        },
    )


def candidate(ctx, source_index=0, *, url=None):
    return NewsItemCandidate(
        source_id=ctx["sources"][source_index].id,
        canonical_url=url or f"https://articles.example.org/{ctx['sources'][0].name.split()[-1]}/story",
        headline="Verified source headline", summary="Short summary", language="mr",
        published_at=None, constituency_id=ctx["constituency"].id, area_id=None,
        captured_by_id=ctx["users"][1].id,
    )


@pytest.mark.anyio
async def test_two_concurrent_workers_never_claim_the_same_job(news_pg):
    ctx = news_pg
    job_id = await ctx["store"].enqueue(
        source_id=ctx["sources"][0].id, requested_by_id=ctx["users"][0].id,
        captured_by_id=ctx["users"][1].id, constituency_id=ctx["constituency"].id,
    )
    ctx["jobs"].append(job_id)
    first, second = await asyncio.gather(
        ctx["store"].claim_next("pg-worker-a", lease_seconds=300),
        ctx["store"].claim_next("pg-worker-b", lease_seconds=300),
    )
    claims = [claim for claim in (first, second) if claim is not None]
    assert len(claims) == 1
    assert claims[0].job_id == job_id
    assert await ctx["store"].fail(
        claims[0], error_code="TEST_FINISHED", safe_message="Test lease closed.", retryable=False
    ) is True


@pytest.mark.anyio
async def test_reclaimed_lease_fences_old_worker_heartbeat_failure_and_completion(news_pg):
    ctx = news_pg
    first = await enqueue_and_claim(ctx, worker="pg-old-worker")
    assert first is not None
    with ctx["factory"]() as db:
        db.execute(update(NewsIngestionJob).where(
            NewsIngestionJob.id == first.job_id
        ).values(lease_expires_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
        db.commit()
    second = await ctx["store"].claim_next("pg-new-worker", lease_seconds=300)
    assert second is not None and second.job_id == first.job_id
    assert second.lease_generation == first.lease_generation + 1
    assert await ctx["store"].heartbeat(first, lease_seconds=300) is False
    assert await ctx["store"].fail(
        first, error_code="STALE", safe_message="Stale worker", retryable=True
    ) is False
    assert await ctx["store"].complete(first, preview(first), ()) is False
    assert await ctx["store"].fail(
        second, error_code="TEST_FINISHED", safe_message="Test lease closed.", retryable=False
    ) is True


@pytest.mark.anyio
async def test_duplicate_canonical_url_from_two_sources_preserves_first_capture_and_records_observations(news_pg):
    ctx = news_pg
    first = await enqueue_and_claim(ctx, 0, "pg-source-a")
    second = await enqueue_and_claim(ctx, 1, "pg-source-b")
    assert first and second
    url = f"https://articles.example.org/{ctx['sources'][0].name.split()[-1]}/shared-story"
    one = candidate(ctx, 0, url=url)
    two = candidate(ctx, 1, url=url)
    assert await ctx["store"].complete(first, preview(first, one), (one,)) is True
    assert await ctx["store"].complete(second, preview(second, two), (two,)) is True
    with ctx["factory"]() as db:
        items = db.scalars(select(NewsItem).where(NewsItem.canonical_url == url)).all()
        observations = db.scalars(select(NewsItemObservation).where(
            NewsItemObservation.canonical_url == url
        )).all()
        assert len(items) == 1
        assert items[0].source_id == first.source_id
        assert items[0].captured_by_id == first.captured_by_id
        assert len(observations) == 2


@pytest.mark.anyio
async def test_source_deactivation_during_fetch_cancels_without_partial_provenance(news_pg):
    ctx = news_pg
    job = await enqueue_and_claim(ctx)
    assert job
    with ctx["factory"]() as db:
        db.execute(update(NewsSource).where(
            NewsSource.id == job.source_id
        ).values(is_active=False))
        db.commit()
    assert await ctx["store"].complete(job, preview(job), ()) is False
    with ctx["factory"]() as db:
        row = db.get(NewsIngestionJob, job.job_id)
        attempts = db.scalar(select(func.count()).select_from(NewsFetchAttempt).where(
            NewsFetchAttempt.job_id == job.job_id
        ))
        assert row.status == "cancelled"
        assert attempts == 0


@pytest.mark.anyio
async def test_invalid_area_or_actor_context_rolls_back_attempt_and_items(news_pg):
    ctx = news_pg
    job = await enqueue_and_claim(ctx)
    assert job
    invalid = candidate(ctx)
    invalid = NewsItemCandidate(
        **{**invalid.__dict__, "captured_by_id": uuid4()}
    )
    with pytest.raises(Exception):
        await ctx["store"].complete(job, preview(job), (invalid,))
    with ctx["factory"]() as db:
        row = db.get(NewsIngestionJob, job.job_id)
        attempts = db.scalar(select(func.count()).select_from(NewsFetchAttempt).where(
            NewsFetchAttempt.job_id == job.job_id
        ))
        assert row.status == "processing"
        assert attempts == 0
    assert await ctx["store"].fail(
        job, error_code="TEST_INVALID_CANDIDATE", safe_message="Test lease closed.", retryable=False
    ) is True


@pytest.mark.anyio
async def test_cancellation_wins_race_and_prevents_late_completion(news_pg):
    ctx = news_pg
    job = await enqueue_and_claim(ctx)
    assert job
    assert await ctx["store"].cancel(job.job_id, actor_id=ctx["users"][0].id) is True
    assert await ctx["store"].complete(job, preview(job), ()) is False
    with ctx["factory"]() as db:
        row = db.get(NewsIngestionJob, job.job_id)
        assert row.status == "cancelled"



@pytest.mark.anyio
async def test_concurrent_duplicate_url_writes_keep_one_item_and_both_observations(news_pg):
    ctx = news_pg
    first = await enqueue_and_claim(ctx, 0, "pg-race-a")
    second = await enqueue_and_claim(ctx, 1, "pg-race-b")
    assert first and second
    url = f"https://articles.example.org/{ctx['sources'][0].name.split()[-1]}/race-story"
    results = await asyncio.gather(
        ctx["store"].complete(first, preview(first, candidate(ctx, 0, url=url)), (candidate(ctx, 0, url=url),)),
        ctx["store"].complete(second, preview(second, candidate(ctx, 1, url=url)), (candidate(ctx, 1, url=url),)),
    )
    assert results == [True, True]
    with ctx["factory"]() as db:
        assert db.scalar(select(func.count()).select_from(NewsItem).where(
            NewsItem.canonical_url == url
        )) == 1
        assert db.scalar(select(func.count()).select_from(NewsItemObservation).where(
            NewsItemObservation.canonical_url == url
        )) == 2


@pytest.mark.anyio
async def test_completion_rolls_back_attempt_item_and_observation_if_audit_fails(news_pg, monkeypatch):
    import app.repositories.news_ingestion as repository_module

    ctx = news_pg
    job = await enqueue_and_claim(ctx, worker="pg-rollback")
    assert job
    article = candidate(ctx)
    def fail_audit(*args, **kwargs):
        raise RuntimeError("simulated audit storage failure")

    monkeypatch.setattr(repository_module, "create_audit_log", fail_audit)
    with pytest.raises(RuntimeError, match="simulated audit"):
        await ctx["store"].complete(job, preview(job, article), (article,))

    with ctx["factory"]() as db:
        assert db.scalar(select(func.count()).select_from(NewsItem).where(
            NewsItem.canonical_url == article.canonical_url
        )) == 0
        assert db.scalar(select(func.count()).select_from(NewsFetchAttempt).where(
            NewsFetchAttempt.job_id == job.job_id
        )) == 0
        assert db.scalar(select(func.count()).select_from(NewsItemObservation).where(
            NewsItemObservation.canonical_url == article.canonical_url
        )) == 0
        assert db.get(NewsIngestionJob, job.job_id).status == "processing"


@pytest.mark.anyio
async def test_inactive_actor_prevents_completion_before_any_provenance_write(news_pg):
    ctx = news_pg
    job = await enqueue_and_claim(ctx, worker="pg-inactive-actor")
    assert job
    with ctx["factory"]() as db:
        db.execute(update(User).where(User.id == job.captured_by_id).values(is_active=False))
        db.commit()

    with pytest.raises(Exception, match="capture actor"):
        await ctx["store"].complete(job, preview(job), ())
    with ctx["factory"]() as db:
        assert db.scalar(select(func.count()).select_from(NewsFetchAttempt).where(
            NewsFetchAttempt.job_id == job.job_id
        )) == 0
    assert await ctx["store"].fail(
        job, error_code="TEST_INACTIVE_ACTOR", safe_message="Test lease closed.", retryable=False
    ) is True


@pytest.mark.anyio
async def test_deactivated_source_cancels_queued_job_before_claim(news_pg):
    ctx = news_pg
    job_id = await ctx["store"].enqueue(
        source_id=ctx["sources"][0].id,
        requested_by_id=ctx["users"][0].id,
        captured_by_id=ctx["users"][1].id,
        constituency_id=ctx["constituency"].id,
    )
    with ctx["factory"]() as db:
        db.execute(update(NewsSource).where(
            NewsSource.id == ctx["sources"][0].id
        ).values(is_active=False))
        db.commit()

    assert await ctx["store"].claim_next("pg-inactive-source", lease_seconds=300) is None
    with ctx["factory"]() as db:
        row = db.get(NewsIngestionJob, job_id)
        assert row.status == "cancelled"
        assert row.error_code == "SOURCE_INACTIVE"


@pytest.mark.anyio
async def test_expired_lease_at_max_attempts_becomes_terminal_failed(news_pg):
    ctx = news_pg
    job_id = await ctx["store"].enqueue(
        source_id=ctx["sources"][0].id,
        requested_by_id=ctx["users"][0].id,
        captured_by_id=ctx["users"][1].id,
        constituency_id=ctx["constituency"].id,
        max_attempts=1,
    )
    with ctx["factory"]() as db:
        db.execute(update(NewsIngestionJob).where(
            NewsIngestionJob.id == job_id
        ).values(status="processing", attempts=1, lease_generation=1,
                 worker_id="expired-worker",
                 heartbeat_at=datetime(2000, 1, 1, tzinfo=timezone.utc),
                 lease_expires_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
        db.commit()

    assert await ctx["store"].recover_expired(limit=10) == 1
    with ctx["factory"]() as db:
        row = db.get(NewsIngestionJob, job_id)
        assert row.status == "failed"
        assert row.error_code == "LEASE_EXPIRED_MAX_ATTEMPTS"
        assert row.worker_id is None and row.lease_expires_at is None


@pytest.mark.anyio
async def test_area_deactivation_before_completion_blocks_all_writes(news_pg, postgres_migrator_engine):
    ctx = news_pg
    job = await enqueue_and_claim(ctx, worker="pg-inactive-area", area_id=ctx["area"].id)
    assert job and job.area_id == ctx["area"].id
    # Area activation is an administrative write, intentionally unavailable
    # to the least-privilege app role used by the worker/store fixture.
    with postgres_migrator_engine.begin() as connection:
        connection.execute(update(ConstituencyArea).where(
            ConstituencyArea.id == ctx["area"].id
        ).values(is_active=False))

    with pytest.raises(Exception, match="Area scope"):
        await ctx["store"].complete(job, preview(job), ())
    with ctx["factory"]() as db:
        assert db.scalar(select(func.count()).select_from(NewsFetchAttempt).where(
            NewsFetchAttempt.job_id == job.job_id
        )) == 0
        assert db.get(NewsIngestionJob, job.job_id).status == "processing"
    assert await ctx["store"].fail(
        job, error_code="TEST_INACTIVE_AREA", safe_message="Test lease closed.", retryable=False
    ) is True
