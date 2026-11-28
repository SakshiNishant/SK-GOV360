from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, select, update
from sqlalchemy.orm import Session

from app.models import (
    Document,
    DocumentVersion,
    DocumentProcessingJob,
    User,
)
from app.services.document_processing.job_service import (
    claim_next_job,
    complete_job,
)


@pytest.fixture
def isolated_document_job(postgres_engine):
    """
    Create isolated committed test records.
    This fixture uses only the guarded sk_gov360_test database.
    """
    required_tables = {
        "documents",
        "document_versions",
        "document_processing_jobs",
    }

    available_tables = set(
        inspect(postgres_engine).get_table_names(schema="knowledge")
    )

    if not required_tables.issubset(available_tables):
        pytest.skip(
            "Knowledge schema is not migrated in sk_gov360_test."
        )

    required_job_columns = {
        "worker_id",
        "lease_expires_at",
        "heartbeat_at",
        "next_retry_at",
        "last_error_at",
        "max_attempts",
        "lease_generation",
    }
    available_job_columns = {
        column["name"]
        for column in inspect(postgres_engine).get_columns(
            "document_processing_jobs",
            schema="knowledge",
        )
    }
    if not required_job_columns.issubset(available_job_columns):
        pytest.skip(
            "Document job lifecycle migration is not applied in sk_gov360_test."
        )

    session = Session(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )

    document_id = None
    version_id = None
    job_id = None

    try:
        # Create an isolated owner visible to all independent worker sessions.
        test_user = User(
            full_name="Document Queue Integration Test",
            username=f"doc_queue_test_{uuid4().hex}",
            password_hash="not-a-real-password-hash",
            is_active=True,
            is_super_admin=False,
        )
        session.add(test_user)
        session.flush()
        user_id = test_user.id

        # Avoid claiming unrelated jobs during concurrency tests.
        now = datetime.now(timezone.utc)

        eligible_count = session.scalar(
            select(func.count())
            .select_from(DocumentProcessingJob)
            .where(
                (
                    (DocumentProcessingJob.status == "queued")
                    & (
                        DocumentProcessingJob.next_retry_at.is_(None)
                        | (DocumentProcessingJob.next_retry_at <= now)
                    )
                )
                | (
                    (DocumentProcessingJob.status == "processing")
                    & (DocumentProcessingJob.lease_expires_at <= now)
                )
            )
        )

        if eligible_count:
            pytest.skip(
                "Existing eligible jobs found; refusing to interfere with them."
            )

        document = Document(
            title=f"PostgreSQL Queue Test {uuid4()}",
            created_by=user_id,
        )
        session.add(document)
        session.flush()
        document_id = document.id

        version = DocumentVersion(
            document_id=document.id,
            version_number=1,
            original_filename="queue-test.pdf",
            storage_key=f"postgres-test/{uuid4()}.pdf",
            mime_type="application/pdf",
            file_size_bytes=128,
            sha256="a" * 64,
            uploaded_by=user_id,
        )
        session.add(version)
        session.flush()
        version_id = version.id

        job = DocumentProcessingJob(
            document_version_id=version.id,
            job_type="document_ingestion",
            status="queued",
            attempts=0,
            max_attempts=3,
            lease_generation=0,
            processing_metadata={},
        )
        session.add(job)
        session.flush()
        job_id = job.id

        session.commit()

        yield {
            "job_id": job_id,
            "version_id": version_id,
            "document_id": document_id,
        }

    finally:
        session.rollback()

        if job_id is not None:
            session.query(DocumentProcessingJob).filter(
                DocumentProcessingJob.id == job_id
            ).delete(synchronize_session=False)

        if version_id is not None:
            session.query(DocumentVersion).filter(
                DocumentVersion.id == version_id
            ).delete(synchronize_session=False)

        if document_id is not None:
            session.query(Document).filter(
                Document.id == document_id
            ).delete(synchronize_session=False)

        if "user_id" in locals():
            session.query(User).filter(
                User.id == user_id
            ).delete(synchronize_session=False)

        session.commit()
        session.close()


def test_postgres_skip_locked_prevents_double_claim(
    postgres_engine,
    isolated_document_job,
):
    """
    Worker B must skip the row locked by Worker A.
    """
    session_a = Session(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    session_b = Session(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        job_a = claim_next_job(
            session_a,
            worker_id="integration-worker-A",
            lease_seconds=120,
        )

        assert job_a is not None
        assert job_a.id == isolated_document_job["job_id"]

        # Session A deliberately keeps its transaction and row lock open.
        job_b = claim_next_job(
            session_b,
            worker_id="integration-worker-B",
            lease_seconds=120,
        )

        assert job_b is None

        session_a.commit()
        session_b.commit()

        persisted = session_b.get(
            DocumentProcessingJob,
            isolated_document_job["job_id"],
        )

        assert persisted.status == "processing"
        assert persisted.worker_id == "integration-worker-A"
        assert persisted.attempts == 1
        assert persisted.lease_generation == 1

    finally:
        session_a.rollback()
        session_b.rollback()
        session_a.close()
        session_b.close()


def test_postgres_lease_reclaim_fences_stale_worker(
    postgres_engine,
    isolated_document_job,
):
    """
    A new lease generation must reject completion from an old worker.
    """
    session_a = Session(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    session_b = Session(
        bind=postgres_engine,
        autoflush=False,
        expire_on_commit=False,
    )

    job_id = isolated_document_job["job_id"]

    try:
        first_claim = claim_next_job(
            session_a,
            worker_id="integration-worker-old",
            lease_seconds=120,
        )

        assert first_claim is not None
        assert first_claim.id == job_id

        old_generation = first_claim.lease_generation
        session_a.commit()

        # Simulate expiry without waiting for the real lease duration.
        session_a.execute(
            update(DocumentProcessingJob)
            .where(DocumentProcessingJob.id == job_id)
            .values(
                lease_expires_at=datetime.now(timezone.utc)
                - timedelta(seconds=1)
            )
        )
        session_a.commit()

        second_claim = claim_next_job(
            session_b,
            worker_id="integration-worker-new",
            lease_seconds=120,
        )

        assert second_claim is not None
        assert second_claim.id == job_id
        assert second_claim.lease_generation > old_generation

        new_generation = second_claim.lease_generation
        session_b.commit()

        # The old worker must not complete the reclaimed job.
        stale_completion = complete_job(
            session_a,
            job_id,
            worker_id="integration-worker-old",
            lease_generation=old_generation,
        )

        assert stale_completion is False
        session_a.rollback()

        current = session_b.get(DocumentProcessingJob, job_id)

        assert current.status == "processing"
        assert current.worker_id == "integration-worker-new"
        assert current.lease_generation == new_generation

    finally:
        session_a.rollback()
        session_b.rollback()
        session_a.close()
        session_b.close()
