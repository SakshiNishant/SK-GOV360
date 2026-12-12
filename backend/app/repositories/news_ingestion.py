"""PostgreSQL-backed durable RSS ingestion queue and atomic persistence adapter.

The queue uses PostgreSQL row locks with SKIP LOCKED; no external broker is
required. All blocking SQLAlchemy work is isolated in asyncio.to_thread calls.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select, update, func
from sqlalchemy.dialects.postgresql import insert

from app.db.session import create_worker_session
from app.models import Constituency, ConstituencyArea, NewsItem, NewsSource, User
from app.models.news_ingestion import (
    NewsFetchAttempt, NewsIngestionJob, NewsItemObservation,
)
from app.services.news_ingestion_candidates import (
    NewsCandidateContractError, NewsItemCandidate, build_news_item_candidates,
)
from app.services.news_ingestion_contracts import NewsIngestionPermanentError
from app.services.audit import create_audit_log
from app.services.news_ingestion_pipeline import RSSIngestionPreview
from app.services.news_ingestion_worker import ClaimedNewsFeedJob

MAX_ATTEMPTS = 20
MAX_BATCH = 500


class NewsIngestionStoreError(NewsIngestionPermanentError):
    """A durable queue operation failed its persisted contract."""


def _worker_id(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 100:
        raise ValueError("worker_id must be non-empty and at most 100 characters")
    if any((ord(char) < 32 and ord(char) != 9) or ord(char) == 127 for char in value):
        raise ValueError("worker_id contains unsafe control characters")
    return value


class PostgresNewsIngestionStore:
    """Implements the worker store with fenced, transactional PostgreSQL writes."""

    async def enqueue(
        self, *, source_id: UUID, requested_by_id: UUID, captured_by_id: UUID,
        constituency_id: UUID, area_id: UUID | None = None,
        max_attempts: int = 3,
    ) -> UUID:
        return await asyncio.to_thread(
            self._enqueue_sync, source_id, requested_by_id, captured_by_id,
            constituency_id, area_id, max_attempts,
        )

    @staticmethod
    def _enqueue_sync(source_id, requested_by_id, captured_by_id,
                      constituency_id, area_id, max_attempts):
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= MAX_ATTEMPTS:
            raise ValueError("max_attempts must be between 1 and 20")
        db = create_worker_session()
        try:
            source = db.scalar(select(NewsSource).where(NewsSource.id == source_id).with_for_update())
            requester = db.get(User, requested_by_id)
            actor = db.get(User, captured_by_id)
            constituency = db.get(Constituency, constituency_id)
            area = db.get(ConstituencyArea, area_id) if area_id else None
            if source is None or not source.is_active:
                raise NewsIngestionStoreError("News source is unavailable")
            if requester is None or not requester.is_active or actor is None or not actor.is_active:
                raise NewsIngestionStoreError("Authorized user is unavailable")
            if constituency is None or not constituency.is_active:
                raise NewsIngestionStoreError("Constituency is unavailable")
            if area_id and (area is None or not area.is_active or area.constituency_id != constituency_id):
                raise NewsIngestionStoreError("Area does not belong to the active constituency")
            language = source.language
            if language not in {"mr", "hi", "en", "unknown"}:
                raise NewsIngestionStoreError("Source language is not supported")
            job = NewsIngestionJob(
                source_id=source.id, feed_url=source.canonical_url,
                requested_by_id=requested_by_id, captured_by_id=captured_by_id,
                constituency_id=constituency_id, area_id=area_id,
                language=language, max_attempts=max_attempts,
            )
            db.add(job)
            db.flush()
            job_id = job.id
            create_audit_log(
                db, requested_by_id, "NEWS_INGESTION_JOB_ENQUEUED", "NEWS_MONITORING",
                record_id=str(job_id), description="RSS ingestion job queued",
                event_category="NEWS_MONITORING", target_type="NEWS_INGESTION_JOB",
                target_id=str(job_id), event_metadata={
                    "requested_by_id": str(requested_by_id),
                    "captured_by_id": str(captured_by_id),
                    "source_id": str(source_id),
                    "constituency_id": str(constituency_id),
                    "language": language,
                },
            )
            db.commit()
            return job_id
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def claim_next(self, worker_id: str, *, lease_seconds: int = 300) -> ClaimedNewsFeedJob | None:
        return await asyncio.to_thread(self._claim_next_sync, worker_id, lease_seconds)

    @staticmethod
    def _claim_next_sync(worker_id: str, lease_seconds: int):
        worker_id = _worker_id(worker_id)
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 10 and 3600")
        db = create_worker_session()
        try:
            now = db.scalar(select(func.clock_timestamp()))
            # Source deactivation policy: queued jobs are cancelled at claim;
            # in-flight jobs are cancelled at final commit if source is inactive.
            inactive = db.execute(
                update(NewsIngestionJob)
                .where(
                    NewsIngestionJob.status == "queued",
                    NewsIngestionJob.source_id == NewsSource.id,
                    NewsSource.is_active.is_(False),
                )
                .values(status="cancelled", completed_at=now, next_retry_at=None,
                        error_code="SOURCE_INACTIVE",
                        error_message="Source was deactivated before processing.")
            )
            del inactive
            due = and_(
                NewsIngestionJob.status == "queued",
                or_(NewsIngestionJob.next_retry_at.is_(None), NewsIngestionJob.next_retry_at <= now),
            )
            expired = and_(
                NewsIngestionJob.status == "processing",
                NewsIngestionJob.lease_expires_at <= now,
            )
            job = db.scalar(
                select(NewsIngestionJob)
                .join(NewsSource, NewsSource.id == NewsIngestionJob.source_id)
                .where(
                    NewsSource.is_active.is_(True),
                    NewsIngestionJob.attempts < NewsIngestionJob.max_attempts,
                    or_(due, expired),
                )
                .order_by(NewsIngestionJob.created_at, NewsIngestionJob.id)
                .limit(1).with_for_update(skip_locked=True, of=NewsIngestionJob)
            )
            if job is None:
                db.commit()
                return None
            if job.lease_generation >= 2_147_483_647:
                job.status = "failed"
                job.completed_at = now
                job.error_code = "LEASE_GENERATION_EXHAUSTED"
                job.error_message = "Job lease generation limit was reached."
                db.commit()
                return None
            job.status = "processing"
            job.worker_id = worker_id
            job.attempts += 1
            job.lease_generation += 1
            job.heartbeat_at = now
            job.lease_expires_at = now + timedelta(seconds=lease_seconds)
            job.next_retry_at = None
            snapshot = ClaimedNewsFeedJob(
                job_id=job.id, source_id=job.source_id, feed_url=job.feed_url,
                worker_id=worker_id, lease_generation=job.lease_generation,
                constituency_id=job.constituency_id, captured_by_id=job.captured_by_id,
                language=job.language, area_id=job.area_id,
            )
            db.commit()
            return snapshot
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def heartbeat(self, job: ClaimedNewsFeedJob, *, lease_seconds: int = 300) -> bool:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 10 and 3600")
        return await asyncio.to_thread(self._heartbeat_sync, job, lease_seconds)

    @staticmethod
    def _heartbeat_sync(job, lease_seconds):
        db = create_worker_session()
        try:
            result = db.execute(
                update(NewsIngestionJob)
                .where(
                    NewsIngestionJob.id == job.job_id,
                    NewsIngestionJob.status == "processing",
                    NewsIngestionJob.worker_id == job.worker_id,
                    NewsIngestionJob.lease_generation == job.lease_generation,
                    NewsIngestionJob.lease_expires_at > func.clock_timestamp(),
                )
                .values(heartbeat_at=func.clock_timestamp(), lease_expires_at=func.clock_timestamp() + timedelta(seconds=lease_seconds))
                .returning(NewsIngestionJob.id)
            )
            renewed = result.scalar_one_or_none() is not None
            db.commit()
            return renewed
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def complete(
        self, job: ClaimedNewsFeedJob, result: RSSIngestionPreview,
        candidates: tuple[NewsItemCandidate, ...],
    ) -> bool:
        if not isinstance(result, RSSIngestionPreview):
            raise NewsIngestionStoreError("A validated RSS preview is required")
        if result.requested_url != job.feed_url:
            raise NewsIngestionStoreError("Fetched feed URL does not match the claimed job")
        try:
            expected = build_news_item_candidates(
                result, source_id=job.source_id, constituency_id=job.constituency_id,
                captured_by_id=job.captured_by_id, language=job.language, area_id=job.area_id,
            )
        except NewsCandidateContractError as exc:
            raise NewsIngestionStoreError("RSS preview violates the NewsItem candidate contract") from exc
        if not isinstance(candidates, tuple) or candidates != expected:
            raise NewsIngestionStoreError("Candidates do not match the validated feed preview and claimed context")
        return await asyncio.to_thread(self._complete_sync, job, result, candidates)

    @staticmethod
    def _complete_sync(job, preview, candidates):
        db = create_worker_session()
        try:
            now = db.scalar(select(func.clock_timestamp()))
            locked = db.scalar(
                select(NewsIngestionJob).where(
                    NewsIngestionJob.id == job.job_id,
                    NewsIngestionJob.status == "processing",
                    NewsIngestionJob.worker_id == job.worker_id,
                    NewsIngestionJob.lease_generation == job.lease_generation,
                    NewsIngestionJob.lease_expires_at > func.clock_timestamp(),
                ).with_for_update()
            )
            if locked is None:
                db.rollback()
                return False

            source = db.scalar(select(NewsSource).where(NewsSource.id == locked.source_id).with_for_update())
            requester = db.scalar(select(User).where(User.id == locked.requested_by_id).with_for_update())
            actor = db.scalar(select(User).where(User.id == locked.captured_by_id).with_for_update())
            constituency = db.scalar(select(Constituency).where(Constituency.id == locked.constituency_id).with_for_update())
            # The application role intentionally has no UPDATE privilege on
            # constituency.areas; PostgreSQL row locks require UPDATE privilege.
            # Re-read the active scope inside the same completion transaction
            # without escalating the worker role's permissions.
            area = db.scalar(select(ConstituencyArea).where(ConstituencyArea.id == locked.area_id)) if locked.area_id else None

            if source is None or not source.is_active:
                locked.status = "cancelled"
                locked.completed_at = now
                locked.worker_id = locked.lease_expires_at = locked.heartbeat_at = None
                locked.error_code = "SOURCE_INACTIVE"
                locked.error_message = "Source was deactivated during feed processing."
                db.commit()
                return False
            if requester is None or not requester.is_active or actor is None or not actor.is_active:
                raise NewsIngestionStoreError("Authorized capture actor is no longer active")
            if constituency is None or not constituency.is_active:
                raise NewsIngestionStoreError("Constituency is no longer active")
            if locked.area_id and (area is None or not area.is_active or area.constituency_id != locked.constituency_id):
                raise NewsIngestionStoreError("Area scope is no longer valid")
            if (
                source.id != job.source_id or locked.constituency_id != job.constituency_id
                or locked.captured_by_id != job.captured_by_id or locked.language != job.language
                or locked.area_id != job.area_id or locked.feed_url != job.feed_url
            ):
                raise NewsIngestionStoreError("Claimed job context no longer matches persisted context")

            provenance = preview.provenance
            attempt = NewsFetchAttempt(
                job_id=locked.id, lease_generation=locked.lease_generation,
                requested_url=preview.requested_url, final_url=preview.final_url,
                fetched_at=datetime.fromisoformat(str(provenance["fetched_at"])),
                http_status=int(provenance["status_code"]),
                content_type=str(provenance["content_type"]),
                redirect_count=int(provenance["redirect_count"]),
                etag=provenance.get("etag"), last_modified=provenance.get("last_modified"),
            )
            db.add(attempt)
            db.flush()

            for candidate in candidates:
                if (
                    candidate.source_id != locked.source_id
                    or candidate.constituency_id != locked.constituency_id
                    or candidate.area_id != locked.area_id
                    or candidate.captured_by_id != locked.captured_by_id
                    or candidate.language != locked.language
                ):
                    raise NewsIngestionStoreError("Candidate context differs from the persisted job")
                inserted_id = db.execute(
                    insert(NewsItem).values(
                        source_id=candidate.source_id, canonical_url=candidate.canonical_url,
                        headline=candidate.headline, summary=candidate.summary,
                        language=candidate.language, published_at=candidate.published_at,
                        constituency_id=candidate.constituency_id, area_id=candidate.area_id,
                        captured_by_id=candidate.captured_by_id, status="captured",
                    ).on_conflict_do_nothing(index_elements=[NewsItem.canonical_url])
                    .returning(NewsItem.id)
                ).scalar_one_or_none()
                item_id = inserted_id or db.scalar(
                    select(NewsItem.id).where(NewsItem.canonical_url == candidate.canonical_url)
                )
                if item_id is None:
                    raise NewsIngestionStoreError("Canonical NewsItem could not be resolved")
                db.execute(
                    insert(NewsItemObservation).values(
                        fetch_attempt_id=attempt.id, news_item_id=item_id,
                        source_id=locked.source_id, canonical_url=candidate.canonical_url,
                        observed_at=attempt.fetched_at,
                    ).on_conflict_do_nothing(
                        index_elements=[NewsItemObservation.fetch_attempt_id, NewsItemObservation.canonical_url]
                    )
                )

            locked.status = "completed"
            locked.completed_at = now
            locked.worker_id = locked.lease_expires_at = locked.heartbeat_at = None
            locked.next_retry_at = None
            locked.error_code = locked.error_message = None
            create_audit_log(
                db, None, "NEWS_INGESTION_JOB_COMPLETED", "NEWS_MONITORING",
                record_id=str(locked.id), description="RSS ingestion job completed",
                event_category="NEWS_MONITORING", target_type="NEWS_INGESTION_JOB",
                target_id=str(locked.id), event_metadata={"source_id": str(locked.source_id),
                "fetch_attempt_id": str(attempt.id), "item_count": len(candidates)},
            )
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def fail(self, job: ClaimedNewsFeedJob, *, error_code: str,
                   safe_message: str, retryable: bool) -> bool:
        return await asyncio.to_thread(self._fail_sync, job, error_code, safe_message, retryable)

    @staticmethod
    def _fail_sync(job, error_code, safe_message, retryable):
        if not error_code or len(error_code) > 100 or len(safe_message) > 500:
            raise ValueError("Failure diagnostics exceed their safe storage contract")
        if any((ord(c) < 32 and ord(c) != 9) or ord(c) == 127 for c in error_code + safe_message):
            raise ValueError("Failure diagnostics contain control characters")
        if not isinstance(retryable, bool):
            raise ValueError("retryable must be boolean")
        db = create_worker_session()
        try:
            now = db.scalar(select(func.clock_timestamp()))
            row = db.scalar(select(NewsIngestionJob).where(
                NewsIngestionJob.id == job.job_id,
                NewsIngestionJob.status == "processing",
                NewsIngestionJob.worker_id == job.worker_id,
                NewsIngestionJob.lease_generation == job.lease_generation,
                NewsIngestionJob.lease_expires_at > func.clock_timestamp(),
            ).with_for_update())
            if row is None:
                db.rollback()
                return False
            row.error_code = error_code
            row.error_message = safe_message
            row.last_error_at = now
            row.worker_id = row.lease_expires_at = row.heartbeat_at = None
            if retryable and row.attempts < row.max_attempts:
                row.status = "queued"
                row.next_retry_at = now + timedelta(seconds=min(30 * (2 ** max(row.attempts - 1, 0)), 1800))
            else:
                row.status = "failed"
                row.completed_at = now
                row.next_retry_at = None
            create_audit_log(
                db, None, "NEWS_INGESTION_JOB_FAILED" if row.status == "failed" else "NEWS_INGESTION_JOB_RETRY_SCHEDULED",
                "NEWS_MONITORING", record_id=str(row.id),
                description="RSS ingestion attempt ended", event_category="NEWS_MONITORING",
                target_type="NEWS_INGESTION_JOB", target_id=str(row.id),
                event_metadata={"error_code": error_code, "status": row.status},
            )
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def recover_expired(self, *, limit: int = 100) -> int:
        return await asyncio.to_thread(self._recover_expired_sync, limit)

    @staticmethod
    def _recover_expired_sync(limit):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_BATCH:
            raise ValueError("limit must be between 1 and 500")
        db = create_worker_session()
        try:
            now = db.scalar(select(func.clock_timestamp()))
            jobs = db.scalars(
                select(NewsIngestionJob).where(
                    NewsIngestionJob.status == "processing",
                    NewsIngestionJob.lease_expires_at <= now,
                ).order_by(NewsIngestionJob.lease_expires_at, NewsIngestionJob.id)
                .limit(limit).with_for_update(skip_locked=True)
            ).all()
            for job in jobs:
                job.worker_id = job.lease_expires_at = job.heartbeat_at = None
                job.last_error_at = now
                job.error_code = "LEASE_EXPIRED"
                job.error_message = "Worker lease expired before completion."
                if job.attempts >= job.max_attempts:
                    job.status = "failed"
                    job.completed_at = now
                    job.next_retry_at = None
                    job.error_code = "LEASE_EXPIRED_MAX_ATTEMPTS"
                else:
                    job.status = "queued"
                    job.next_retry_at = now
            db.commit()
            return len(jobs)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    async def cancel(self, job_id: UUID, *, actor_id: UUID) -> bool:
        return await asyncio.to_thread(self._cancel_sync, job_id, actor_id)

    @staticmethod
    def _cancel_sync(job_id, actor_id):
        db = create_worker_session()
        try:
            row = db.scalar(select(NewsIngestionJob).where(
                NewsIngestionJob.id == job_id,
                NewsIngestionJob.status.in_([ "queued", "processing" ]),
            ).with_for_update())
            if row is None:
                return False
            row.status = "cancelled"
            row.completed_at = db.scalar(select(func.clock_timestamp()))
            row.worker_id = row.lease_expires_at = row.heartbeat_at = None
            row.next_retry_at = None
            row.error_code = "CANCELLED_BY_OPERATOR"
            row.error_message = "Job was cancelled by an authorized operator."
            actor = db.scalar(select(User).where(User.id == actor_id).with_for_update())
            if actor is None or not actor.is_active:
                db.rollback()
                return False
            create_audit_log(
                db, actor_id, "NEWS_INGESTION_JOB_CANCELLED", "NEWS_MONITORING",
                record_id=str(row.id), description="RSS ingestion job cancelled",
                event_category="NEWS_MONITORING", target_type="NEWS_INGESTION_JOB",
                target_id=str(row.id), event_metadata={"cancelled_by_id": str(actor_id)},
            )
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
