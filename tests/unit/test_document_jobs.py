from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.models import DocumentProcessingJob
from app.services.document_processing.job_service import (
    DOCUMENT_INGESTION_JOB,
    claim_next_job,
    complete_job,
    enqueue_document_processing_job,
    fail_job,
    heartbeat_job,
    recover_stale_jobs,
)


class FakeDB:
    def __init__(self, existing_job=None):
        self.existing_job = existing_job
        self.added = []
        self.flush_called = False
        self.commit_called = False
        self.execute_called = False

    def execute(self, statement):
        self.execute_called = True
        return None

    def scalar(self, statement):
        return self.existing_job

    def add(self, instance):
        self.added.append(instance)

    def flush(self):
        self.flush_called = True

    def commit(self):
        self.commit_called = True


def test_enqueue_creates_queued_job():
    version_id = uuid4()
    version = SimpleNamespace(id=version_id)
    db = FakeDB()

    job = enqueue_document_processing_job(db, version)

    assert isinstance(job, DocumentProcessingJob)
    assert job.document_version_id == version_id
    assert job.job_type == DOCUMENT_INGESTION_JOB
    assert job.status == "queued"
    assert job.attempts == 0
    assert job.processing_metadata == {}
    assert db.added == [job]
    assert db.execute_called is True
    assert db.flush_called is True
    assert db.commit_called is False


def test_enqueue_returns_existing_job():
    version_id = uuid4()

    existing_job = SimpleNamespace(
        document_version_id=version_id,
        job_type=DOCUMENT_INGESTION_JOB,
        status="completed",
    )

    db = FakeDB(existing_job=existing_job)
    version = SimpleNamespace(id=version_id)

    result = enqueue_document_processing_job(db, version)

    assert result is existing_job
    assert db.added == []
    assert db.execute_called is True
    assert db.flush_called is False
    assert db.commit_called is False


def test_enqueue_rejects_unflushed_version():
    db = FakeDB()
    version = SimpleNamespace(id=None)

    with pytest.raises(ValueError):
        enqueue_document_processing_job(db, version)

    assert db.added == []
    assert db.flush_called is False
    assert db.commit_called is False
class LifecycleResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class LifecycleDB:
    def __init__(self, job=None, result_value=None, stale_jobs=None):
        self.job = job
        self.result_value = result_value
        self.stale_jobs = stale_jobs or []
        self.statement = None
        self.flush_called = False

    def scalar(self, statement):
        self.select_statement = statement
        return self.job

    def execute(self, statement):
        self.statement = statement
        return LifecycleResult(self.result_value)

    def scalars(self, statement):
        self.select_statement = statement
        return SimpleNamespace(all=lambda: self.stale_jobs)

    def flush(self):
        self.flush_called = True


def make_processing_job(**overrides):
    values = {
        "id": uuid4(),
        "document_version_id": uuid4(),
        "status": "processing",
        "worker_id": "worker-1",
        "attempts": 1,
        "max_attempts": 3,
        "lease_generation": 1,
        "started_at": None,
        "heartbeat_at": None,
        "lease_expires_at": datetime.now(timezone.utc) + timedelta(minutes=2),
        "next_retry_at": None,
        "completed_at": None,
        "error_code": None,
        "error_message": None,
        "last_error_at": None,
        "created_at": datetime.now(timezone.utc),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_claim_next_job_sets_worker_lease_and_generation():
    job = make_processing_job(
        status="queued",
        worker_id=None,
        attempts=0,
        lease_generation=0,
        lease_expires_at=None,
    )
    db = LifecycleDB(job=job)

    claimed = claim_next_job(db, "worker-1", lease_seconds=60)

    assert claimed is job
    assert job.status == "processing"
    assert job.worker_id == "worker-1"
    assert job.attempts == 1
    assert job.lease_generation == 1
    assert job.lease_expires_at > datetime.now(timezone.utc)
    assert db.flush_called is True

    sql = str(db.select_statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE SKIP LOCKED" in sql


def test_claim_query_includes_processing_jobs_with_null_lease():
    db = LifecycleDB()

    claim_next_job(db, "worker-1", lease_seconds=60)

    sql = str(db.select_statement.compile(dialect=postgresql.dialect()))
    assert "lease_expires_at IS NULL" in sql


def test_claim_next_job_rejects_invalid_worker():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        claim_next_job(db, "", lease_seconds=60)

    with pytest.raises(ValueError):
        claim_next_job(db, "x" * 101, lease_seconds=60)


def test_claim_next_job_rejects_invalid_lease_duration():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        claim_next_job(db, "worker-1", lease_seconds=5)

    with pytest.raises(ValueError):
        claim_next_job(db, "worker-1", lease_seconds=3601)


def test_heartbeat_renews_current_lease():
    job_id = uuid4()
    db = LifecycleDB(result_value=job_id)

    result = heartbeat_job(
        db,
        job_id,
        "worker-1",
        lease_generation=4,
        lease_seconds=60,
    )

    assert result is True
    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert "lease_generation" in sql
    assert "worker_id" in sql


def test_heartbeat_rejects_stale_worker():
    db = LifecycleDB(result_value=None)

    result = heartbeat_job(
        db,
        uuid4(),
        "old-worker",
        lease_generation=1,
    )

    assert result is False


def test_complete_job_rejects_stale_worker():
    db = LifecycleDB(result_value=None)

    result = complete_job(
        db,
        uuid4(),
        "old-worker",
        lease_generation=1,
    )

    assert result is False


def test_fail_job_schedules_retry_with_backoff():
    job = make_processing_job(attempts=2, max_attempts=3)
    db = LifecycleDB(job=job)

    result = fail_job(
        db,
        job.id,
        "worker-1",
        lease_generation=1,
        error_code="EXTRACT_ERROR",
        error_message="Temporary extraction error",
        retry_base_seconds=10,
        retry_max_seconds=60,
    )

    assert result is True
    assert job.status == "queued"
    assert job.worker_id is None
    assert job.lease_expires_at is None
    assert job.next_retry_at is not None
    assert job.error_code == "EXTRACT_ERROR"
    assert db.flush_called is True


def test_fail_job_marks_exhausted_job_failed():
    job = make_processing_job(attempts=3, max_attempts=3)
    db = LifecycleDB(job=job)

    result = fail_job(
        db,
        job.id,
        "worker-1",
        lease_generation=1,
        error_code="FINAL_ERROR",
        error_message="No attempts remaining",
    )

    assert result is True
    assert job.status == "failed"
    assert job.completed_at is not None
    assert job.next_retry_at is None


def test_fail_job_marks_permanent_error_failed_immediately():
    job = make_processing_job(attempts=1, max_attempts=3)
    db = LifecycleDB(job=job)

    result = fail_job(
        db,
        job.id,
        "worker-1",
        lease_generation=1,
        error_code="OCR_REQUIRED",
        error_message="OCR processing is not available.",
        retryable=False,
    )

    assert result is True
    assert job.status == "failed"
    assert job.completed_at is not None
    assert job.next_retry_at is None
    assert job.worker_id is None
    assert job.lease_expires_at is None
    assert job.heartbeat_at is None
    assert job.error_code == "OCR_REQUIRED"
    assert db.flush_called is True


@pytest.mark.parametrize("retryable", [1, 0, None, "false"])
def test_fail_job_rejects_non_boolean_retryable(retryable):
    with pytest.raises(ValueError):
        fail_job(
            LifecycleDB(job=make_processing_job()),
            uuid4(),
            "worker-1",
            lease_generation=1,
            error_code="ERROR",
            error_message="message",
            retryable=retryable,
        )


def test_fail_job_rejects_invalid_retry_configuration():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        fail_job(
            db, uuid4(), "worker-1", 1,
            "ERROR", "message",
            retry_base_seconds=0,
        )

    with pytest.raises(ValueError):
        fail_job(
            db, uuid4(), "worker-1", 1,
            "ERROR", "message",
            retry_base_seconds=30,
            retry_max_seconds=10,
        )


def test_recover_stale_jobs_requeues_remaining_attempts():
    job = make_processing_job(
        attempts=1,
        max_attempts=3,
        lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    db = LifecycleDB(stale_jobs=[job])

    recovered = recover_stale_jobs(db)

    assert recovered == 1
    assert job.status == "queued"
    assert job.worker_id is None
    assert job.lease_expires_at is None
    assert job.next_retry_at is not None
    assert db.flush_called is True


def test_recover_stale_jobs_recovers_null_lease():
    job = make_processing_job(
        attempts=1,
        max_attempts=3,
        lease_expires_at=None,
    )
    db = LifecycleDB(stale_jobs=[job])

    recovered = recover_stale_jobs(db)

    assert recovered == 1
    assert job.status == "queued"
    assert job.worker_id is None
    assert job.lease_expires_at is None
    assert job.next_retry_at is not None
    assert job.error_code == "LEASE_EXPIRED"


def test_recover_stale_jobs_fails_null_lease_after_max_attempts():
    job = make_processing_job(
        attempts=3,
        max_attempts=3,
        lease_expires_at=None,
    )
    db = LifecycleDB(stale_jobs=[job])

    recovered = recover_stale_jobs(db)

    assert recovered == 1
    assert job.status == "failed"
    assert job.error_code == "LEASE_EXPIRED_MAX_ATTEMPTS"
    assert job.completed_at is not None


def test_recover_stale_jobs_fails_exhausted_attempts():
    job = make_processing_job(
        attempts=3,
        max_attempts=3,
        lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    db = LifecycleDB(stale_jobs=[job])

    recovered = recover_stale_jobs(db)

    assert recovered == 1
    assert job.status == "failed"
    assert job.error_code == "LEASE_EXPIRED_MAX_ATTEMPTS"
    assert job.completed_at is not None
    assert job.worker_id is None

def test_complete_job_successfully_releases_lease():
    job_id = uuid4()
    db = LifecycleDB(result_value=job_id)

    result = complete_job(
        db,
        job_id,
        "worker-1",
        lease_generation=3,
    )

    assert result is True

    compiled = db.statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    # SQLAlchemy binds values separately instead of embedding SQL literals.
    assert "completed" in compiled.params.values()
    assert "SET status=" in sql
    assert "worker_id=" in sql
    assert "lease_expires_at=" in sql
    assert "heartbeat_at=" in sql
    assert "next_retry_at=" in sql
    assert "lease_generation" in sql
    assert None in compiled.params.values()


def test_complete_job_rejects_expired_lease():
    db = LifecycleDB(result_value=None)

    result = complete_job(
        db,
        uuid4(),
        "worker-1",
        lease_generation=3,
    )

    assert result is False

    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert "lease_expires_at" in sql


def test_fail_job_rejects_stale_worker():
    db = LifecycleDB(job=None)

    result = fail_job(
        db,
        uuid4(),
        "old-worker",
        lease_generation=1,
        error_code="STALE_ERROR",
        error_message="Old worker must not change job state",
    )

    assert result is False
    assert db.flush_called is False


def test_lifecycle_functions_reject_invalid_worker_id():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        heartbeat_job(db, uuid4(), "", lease_generation=1)

    with pytest.raises(ValueError):
        complete_job(db, uuid4(), "", lease_generation=1)

    with pytest.raises(ValueError):
        fail_job(
            db,
            uuid4(),
            "",
            lease_generation=1,
            error_code="ERROR",
            error_message="message",
        )


def test_fail_job_rejects_retry_base_above_upper_limit():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        fail_job(
            db,
            uuid4(),
            "worker-1",
            lease_generation=1,
            error_code="ERROR",
            error_message="message",
            retry_base_seconds=86401,
        )


def test_fail_job_rejects_retry_max_above_upper_limit():
    db = LifecycleDB()

    with pytest.raises(ValueError):
        fail_job(
            db,
            uuid4(),
            "worker-1",
            lease_generation=1,
            error_code="ERROR",
            error_message="message",
            retry_base_seconds=30,
            retry_max_seconds=604801,
        )



@pytest.mark.parametrize(
    "worker_id",
    [None, 123, True, "", "   ", "x" * 101],
)
def test_worker_id_rejects_non_string_and_invalid_values(worker_id):
    db = LifecycleDB()

    with pytest.raises(ValueError):
        claim_next_job(db, worker_id, lease_seconds=60)


@pytest.mark.parametrize("lease_seconds", [True, False, 1.5, "60", None])
def test_claim_rejects_non_integer_lease_duration(lease_seconds):
    with pytest.raises(ValueError):
        claim_next_job(LifecycleDB(), "worker-1", lease_seconds=lease_seconds)


@pytest.mark.parametrize("lease_seconds", [True, 1.5, "60", None])
def test_heartbeat_rejects_non_integer_lease_duration(lease_seconds):
    with pytest.raises(ValueError):
        heartbeat_job(
            LifecycleDB(),
            uuid4(),
            "worker-1",
            lease_generation=1,
            lease_seconds=lease_seconds,
        )


@pytest.mark.parametrize(
    "parameter,value",
    [
        ("retry_base_seconds", True),
        ("retry_base_seconds", 1.5),
        ("retry_base_seconds", "30"),
        ("retry_max_seconds", True),
        ("retry_max_seconds", 1.5),
        ("retry_max_seconds", "60"),
    ],
)
def test_fail_job_rejects_non_integer_retry_configuration(parameter, value):
    kwargs = {
        "retry_base_seconds": 30,
        "retry_max_seconds": 60,
    }
    kwargs[parameter] = value

    with pytest.raises(ValueError):
        fail_job(
            LifecycleDB(),
            uuid4(),
            "worker-1",
            lease_generation=1,
            error_code="ERROR",
            error_message="message",
            **kwargs,
        )
