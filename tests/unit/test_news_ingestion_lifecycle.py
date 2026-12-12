from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.services.news_ingestion_lifecycle import (
    NewsIngestionJobState,
    NewsJobTransitionError,
    claim_job,
    complete_job,
    fail_job,
    heartbeat_job,
    recover_expired_job,
)

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)


def test_claim_increments_attempt_and_generation_and_sets_lease():
    claimed = claim_job(NewsIngestionJobState(), "worker-a", NOW, lease_seconds=120)
    assert claimed.status == "processing"
    assert claimed.attempts == 1
    assert claimed.lease_generation == 1
    assert claimed.worker_id == "worker-a"
    assert claimed.heartbeat_at == NOW
    assert claimed.lease_expires_at == NOW + timedelta(seconds=120)


def test_claim_respects_retry_schedule_and_attempt_limit():
    waiting = replace(NewsIngestionJobState(), next_retry_at=NOW + timedelta(seconds=1))
    assert claim_job(waiting, "worker-a", NOW) is None
    exhausted = replace(NewsIngestionJobState(), attempts=3)
    assert claim_job(exhausted, "worker-a", NOW) is None


def test_expired_processing_lease_can_be_reclaimed_with_new_generation():
    original = NewsIngestionJobState(
        status="processing", attempts=1, lease_generation=1, worker_id="old",
        heartbeat_at=NOW - timedelta(minutes=10),
        lease_expires_at=NOW - timedelta(seconds=1),
    )
    claimed = claim_job(original, "new", NOW)
    assert claimed.worker_id == "new"
    assert claimed.attempts == 2
    assert claimed.lease_generation == 2


def test_heartbeat_requires_current_live_lease_owner_and_generation():
    claimed = claim_job(NewsIngestionJobState(), "worker-a", NOW)
    extended = heartbeat_job(claimed, "worker-a", 1, NOW + timedelta(seconds=30), 600)
    assert extended.lease_expires_at == NOW + timedelta(seconds=630)
    assert heartbeat_job(claimed, "other", 1, NOW + timedelta(seconds=1)) is None
    assert heartbeat_job(claimed, "worker-a", 2, NOW + timedelta(seconds=1)) is None
    assert heartbeat_job(claimed, "worker-a", 1, NOW + timedelta(seconds=300)) is None


def test_complete_requires_live_lease_and_clears_lease_fields():
    claimed = claim_job(NewsIngestionJobState(), "worker-a", NOW)
    completed = complete_job(claimed, "worker-a", 1, NOW + timedelta(seconds=1))
    assert completed.status == "completed"
    assert completed.completed_at == NOW + timedelta(seconds=1)
    assert completed.worker_id is None
    assert completed.lease_expires_at is None
    assert complete_job(claimed, "worker-a", 2, NOW) is None


def test_retryable_failure_uses_exponential_backoff_and_clears_lease():
    claimed = claim_job(NewsIngestionJobState(), "worker-a", NOW)
    failed = fail_job(
        claimed, "worker-a", 1, NOW + timedelta(seconds=1),
        "FETCH_TIMEOUT", "Feed timed out", retry_base_seconds=10, retry_max_seconds=30,
    )
    assert failed.status == "queued"
    assert failed.next_retry_at == NOW + timedelta(seconds=11)
    assert failed.error_code == "FETCH_TIMEOUT"
    assert failed.worker_id is None
    assert failed.lease_expires_at is None


def test_backoff_caps_and_nonretryable_or_exhausted_failure_is_terminal():
    state = NewsIngestionJobState(
        status="processing", attempts=3, max_attempts=3, lease_generation=3,
        worker_id="worker-a", heartbeat_at=NOW,
        lease_expires_at=NOW + timedelta(minutes=5),
    )
    terminal = fail_job(state, "worker-a", 3, NOW, "BAD_XML", "Invalid XML")
    assert terminal.status == "failed"
    assert terminal.completed_at == NOW
    assert terminal.next_retry_at is None


def test_expired_lease_recovery_requeues_or_marks_exhausted():
    live = claim_job(NewsIngestionJobState(), "worker-a", NOW)
    assert recover_expired_job(live, NOW + timedelta(seconds=1)) is None
    recovered = recover_expired_job(live, NOW + timedelta(minutes=6))
    assert recovered.status == "queued"
    assert recovered.next_retry_at == NOW + timedelta(minutes=6)
    assert recovered.error_code == "LEASE_EXPIRED"

    exhausted = replace(live, attempts=3, max_attempts=3)
    terminal = recover_expired_job(exhausted, NOW + timedelta(minutes=6))
    assert terminal.status == "failed"
    assert terminal.error_code == "LEASE_EXPIRED_MAX_ATTEMPTS"


@pytest.mark.parametrize("kwargs", [
    {"lease_seconds": 1},
    {"lease_seconds": True},
])
def test_invalid_claim_lease_duration_is_rejected(kwargs):
    with pytest.raises(NewsJobTransitionError):
        claim_job(NewsIngestionJobState(), "worker-a", NOW, **kwargs)


def test_naive_time_and_invalid_worker_are_rejected():
    with pytest.raises(NewsJobTransitionError):
        claim_job(NewsIngestionJobState(), "worker-a", datetime(2026, 12, 11))
    with pytest.raises(NewsJobTransitionError):
        claim_job(NewsIngestionJobState(), " ", NOW)


def test_stale_worker_cannot_complete_after_lease_generation_changes():
    old = claim_job(NewsIngestionJobState(), "worker-old", NOW)
    reclaimed = claim_job(
        replace(old, lease_expires_at=NOW - timedelta(seconds=1)),
        "worker-new", NOW,
    )
    assert complete_job(reclaimed, "worker-old", 1, NOW) is None
    assert complete_job(reclaimed, "worker-new", 2, NOW) is not None


@pytest.mark.parametrize(
    ("attempts", "base", "maximum", "expected_seconds"),
    [
        (1, 10, 300, 10),
        (2, 10, 300, 20),
        (3, 10, 25, 25),
        (8, 10, 25, 25),
    ],
)
def test_retry_backoff_is_exponential_and_respects_configured_cap(
    attempts, base, maximum, expected_seconds,
):
    state = NewsIngestionJobState(
        status="processing", attempts=attempts, max_attempts=10,
        lease_generation=attempts, worker_id="worker-a",
        heartbeat_at=NOW, lease_expires_at=NOW + timedelta(minutes=5),
    )
    queued = fail_job(
        state, "worker-a", attempts, NOW, "FETCH_FAILED", "Safe message",
        retry_base_seconds=base, retry_max_seconds=maximum,
    )
    assert queued.status == "queued"
    assert queued.next_retry_at == NOW + timedelta(seconds=expected_seconds)


@pytest.mark.parametrize(
    ("error_code", "error_message"),
    [
        ("X" * 101, "Safe message"),
        ("FETCH_FAILED", "M" * 501),
        ("FETCH\nFAILED", "Safe message"),
        ("FETCH_FAILED", "unsafe\rmessage"),
        (" ", "Safe message"),
    ],
)
def test_failure_diagnostics_are_bounded_and_reject_control_characters(error_code, error_message):
    claimed = claim_job(NewsIngestionJobState(), "worker-a", NOW)
    with pytest.raises(NewsJobTransitionError):
        fail_job(claimed, "worker-a", 1, NOW, error_code, error_message)


def test_job_state_rejects_unbounded_or_unsafe_worker_and_error_fields():
    with pytest.raises(NewsJobTransitionError):
        NewsIngestionJobState(
            status="processing", attempts=1, lease_generation=1,
            worker_id="w" * 101, heartbeat_at=NOW,
            lease_expires_at=NOW + timedelta(minutes=5),
        )
    with pytest.raises(NewsJobTransitionError):
        NewsIngestionJobState(error_code="E" * 101)
    with pytest.raises(NewsJobTransitionError):
        NewsIngestionJobState(error_message="M" * 501)
