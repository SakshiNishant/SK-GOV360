from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select, update

from app.models.document import DocumentProcessingJob, DocumentVersion


DOCUMENT_INGESTION_JOB = "document_ingestion"

MIN_LEASE_SECONDS = 10
MAX_LEASE_SECONDS = 3600
MIN_RETRY_BASE_SECONDS = 1
MAX_RETRY_BASE_SECONDS = 86400
MIN_RETRY_MAX_SECONDS = 1
MAX_RETRY_MAX_SECONDS = 604800


def _utc_now():
    return datetime.now(timezone.utc)


def _validate_worker_id(worker_id):
    if (
        not isinstance(worker_id, str)
        or not worker_id.strip()
        or len(worker_id) > 100
    ):
        raise ValueError("worker_id must be a non-empty string of at most 100 characters")

    return worker_id


def _validate_integer_range(value, name, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")

    if value < minimum or value > maximum:
        raise ValueError(
            f"{name} must be between {minimum} and {maximum}"
        )

    return value


def _validate_lease_seconds(lease_seconds):
    return _validate_integer_range(
        lease_seconds,
        "lease_seconds",
        MIN_LEASE_SECONDS,
        MAX_LEASE_SECONDS,
    )


def _validate_lease_generation(lease_generation):
    return _validate_integer_range(
        lease_generation,
        "lease_generation",
        1,
        2_147_483_647,
    )


def enqueue_document_processing_job(db, version):
    if version is None or getattr(version, "id", None) is None:
        raise ValueError("A persisted document version is required")

    version_id = version.id

    # Lock the version while checking for an existing ingestion job.
    db.execute(
        select(DocumentVersion.id)
        .where(DocumentVersion.id == version_id)
        .with_for_update()
    )

    existing = db.scalar(
        select(DocumentProcessingJob).where(
            DocumentProcessingJob.document_version_id == version_id,
            DocumentProcessingJob.job_type == DOCUMENT_INGESTION_JOB,
        )
    )

    if existing is not None:
        return existing

    job = DocumentProcessingJob(
        document_version_id=version_id,
        job_type=DOCUMENT_INGESTION_JOB,
        status="queued",
        attempts=0,
        processing_metadata={},
    )

    db.add(job)
    db.flush()

    return job


def claim_next_job(db, worker_id, lease_seconds=300):
    worker_id = _validate_worker_id(worker_id)
    lease_seconds = _validate_lease_seconds(lease_seconds)

    now = _utc_now()

    queued_and_due = and_(
        DocumentProcessingJob.status == "queued",
        or_(
            DocumentProcessingJob.next_retry_at.is_(None),
            DocumentProcessingJob.next_retry_at <= now,
        ),
    )

    processing_and_expired = and_(
        DocumentProcessingJob.status == "processing",
        or_(
            DocumentProcessingJob.lease_expires_at.is_(None),
            DocumentProcessingJob.lease_expires_at <= now,
        ),
    )

    statement = (
        select(DocumentProcessingJob)
        .where(
            DocumentProcessingJob.attempts
            < DocumentProcessingJob.max_attempts,
            or_(queued_and_due, processing_and_expired),
        )
        .order_by(
            DocumentProcessingJob.created_at,
            DocumentProcessingJob.id,
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    job = db.scalar(statement)

    if job is None:
        return None

    job.status = "processing"
    job.worker_id = worker_id
    job.attempts += 1
    job.lease_generation += 1
    job.started_at = now
    job.heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.next_retry_at = None

    db.execute(
        update(DocumentVersion)
        .where(DocumentVersion.id == job.document_version_id)
        .values(processing_status="processing")
    )

    db.flush()

    return job


def heartbeat_job(
    db,
    job_id,
    worker_id,
    lease_generation,
    lease_seconds=300,
):
    worker_id = _validate_worker_id(worker_id)
    lease_generation = _validate_lease_generation(lease_generation)
    lease_seconds = _validate_lease_seconds(lease_seconds)

    now = _utc_now()

    statement = (
        update(DocumentProcessingJob)
        .where(
            DocumentProcessingJob.id == job_id,
            DocumentProcessingJob.status == "processing",
            DocumentProcessingJob.worker_id == worker_id,
            DocumentProcessingJob.lease_generation == lease_generation,
            DocumentProcessingJob.lease_expires_at > now,
        )
        .values(
            heartbeat_at=now,
            lease_expires_at=now + timedelta(seconds=lease_seconds),
        )
        .returning(DocumentProcessingJob.id)
    )

    result = db.execute(statement)
    return result.scalar_one_or_none() is not None


def complete_job(
    db,
    job_id,
    worker_id,
    lease_generation,
):
    worker_id = _validate_worker_id(worker_id)
    lease_generation = _validate_lease_generation(lease_generation)

    now = _utc_now()

    statement = (
        update(DocumentProcessingJob)
        .where(
            DocumentProcessingJob.id == job_id,
            DocumentProcessingJob.status == "processing",
            DocumentProcessingJob.worker_id == worker_id,
            DocumentProcessingJob.lease_generation == lease_generation,
            DocumentProcessingJob.lease_expires_at > now,
        )
        .values(
            status="completed",
            completed_at=now,
            worker_id=None,
            lease_expires_at=None,
            heartbeat_at=None,
            next_retry_at=None,
        )
        .returning(DocumentProcessingJob.id)
    )

    result = db.execute(statement)
    return result.scalar_one_or_none() is not None


def fail_job(
    db,
    job_id,
    worker_id,
    lease_generation,
    error_code,
    error_message,
    retry_base_seconds=30,
    retry_max_seconds=1800,
    retryable=True,
):
    worker_id = _validate_worker_id(worker_id)
    lease_generation = _validate_lease_generation(lease_generation)

    retry_base_seconds = _validate_integer_range(
        retry_base_seconds,
        "retry_base_seconds",
        MIN_RETRY_BASE_SECONDS,
        MAX_RETRY_BASE_SECONDS,
    )

    retry_max_seconds = _validate_integer_range(
        retry_max_seconds,
        "retry_max_seconds",
        MIN_RETRY_MAX_SECONDS,
        MAX_RETRY_MAX_SECONDS,
    )

    if retry_max_seconds < retry_base_seconds:
        raise ValueError(
            "retry_max_seconds must be greater than or equal to retry_base_seconds"
        )

    if not isinstance(error_code, str) or not error_code.strip():
        raise ValueError("error_code must be a non-empty string")

    if not isinstance(error_message, str):
        raise ValueError("error_message must be a string")

    if not isinstance(retryable, bool):
        raise ValueError("retryable must be a boolean")

    now = _utc_now()

    job = db.scalar(
        select(DocumentProcessingJob)
        .where(
            DocumentProcessingJob.id == job_id,
            DocumentProcessingJob.status == "processing",
            DocumentProcessingJob.worker_id == worker_id,
            DocumentProcessingJob.lease_generation == lease_generation,
            DocumentProcessingJob.lease_expires_at > now,
        )
        .with_for_update()
    )

    if job is None:
        return False

    job.error_code = error_code[:100]
    job.error_message = error_message
    job.last_error_at = now

    job.worker_id = None
    job.lease_expires_at = None
    job.heartbeat_at = None

    if retryable and job.attempts < job.max_attempts:
        delay = min(
            retry_base_seconds * (2 ** max(job.attempts - 1, 0)),
            retry_max_seconds,
        )

        job.status = "queued"
        job.next_retry_at = now + timedelta(seconds=delay)
    else:
        job.status = "failed"
        job.completed_at = now
        job.next_retry_at = None

    db.flush()

    return True


def recover_stale_jobs(db):
    now = _utc_now()

    statement = (
        select(DocumentProcessingJob)
        .where(
            DocumentProcessingJob.status == "processing",
            or_(
                DocumentProcessingJob.lease_expires_at.is_(None),
                DocumentProcessingJob.lease_expires_at <= now,
            ),
        )
        .order_by(
            DocumentProcessingJob.created_at,
            DocumentProcessingJob.id,
        )
        .with_for_update(skip_locked=True)
    )

    jobs = db.scalars(statement).all()

    recovered = 0

    for job in jobs:
        exhausted = job.attempts >= job.max_attempts

        job.error_code = (
            "LEASE_EXPIRED_MAX_ATTEMPTS"
            if exhausted
            else "LEASE_EXPIRED"
        )
        job.error_message = (
            "Worker lease expired and maximum attempts were exhausted."
            if exhausted
            else "Worker lease expired before job completion."
        )
        job.last_error_at = now

        job.worker_id = None
        job.lease_expires_at = None
        job.heartbeat_at = None

        if exhausted:
            job.status = "failed"
            job.completed_at = now
            job.next_retry_at = None
            version_status = "failed"
        else:
            job.status = "queued"
            job.next_retry_at = now
            version_status = "pending"

        db.execute(
            update(DocumentVersion)
            .where(DocumentVersion.id == job.document_version_id)
            .values(processing_status=version_status)
        )

        recovered += 1

    if recovered:
        db.flush()

    return recovered
