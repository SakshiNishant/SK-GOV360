"""Pure lifecycle contract for future News Monitoring ingestion jobs.

No database, queue, worker thread, or network operations belong in this module.
Persistence adapters must enforce the same transitions atomically and fence every
worker action with both worker_id and lease_generation.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Literal

JobStatus = Literal["queued", "processing", "completed", "failed", "cancelled"]

MIN_LEASE_SECONDS = 10
MAX_LEASE_SECONDS = 3600
MIN_RETRY_SECONDS = 1
MAX_RETRY_SECONDS = 604800
MAX_ATTEMPTS = 20
MAX_LEASE_GENERATION = 2_147_483_647
MAX_WORKER_ID_LENGTH = 100
MAX_ERROR_CODE_LENGTH = 100
MAX_ERROR_MESSAGE_LENGTH = 500


class NewsJobTransitionError(ValueError):
    """A requested job transition violates the lifecycle contract."""


@dataclass(frozen=True)
class NewsIngestionJobState:
    status: JobStatus = "queued"
    attempts: int = 0
    max_attempts: int = 3
    lease_generation: int = 0
    worker_id: str | None = None
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    next_retry_at: datetime | None = None
    completed_at: datetime | None = None
    last_error_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if self.status not in {"queued", "processing", "completed", "failed", "cancelled"}:
            raise NewsJobTransitionError("Unsupported job status")
        _integer(self.attempts, "attempts", 0, MAX_ATTEMPTS)
        _integer(self.max_attempts, "max_attempts", 1, MAX_ATTEMPTS)
        if self.attempts > self.max_attempts:
            raise NewsJobTransitionError("attempts cannot exceed max_attempts")
        _integer(self.lease_generation, "lease_generation", 0, MAX_LEASE_GENERATION)
        for name in ("lease_expires_at", "heartbeat_at", "next_retry_at", "completed_at", "last_error_at"):
            value = getattr(self, name)
            if value is not None:
                _aware(value, name)
        if self.worker_id is not None:
            _worker_id(self.worker_id)
        if self.error_code is not None:
            _bounded_error_text(self.error_code, "error_code", MAX_ERROR_CODE_LENGTH, required=True)
        if self.error_message is not None:
            _bounded_error_text(self.error_message, "error_message", MAX_ERROR_MESSAGE_LENGTH, required=False)
        if self.status == "processing":
            if not self.worker_id or self.lease_expires_at is None or self.heartbeat_at is None:
                raise NewsJobTransitionError("Processing jobs require an owner and active lease timestamps")
        elif self.worker_id is not None or self.lease_expires_at is not None or self.heartbeat_at is not None:
            raise NewsJobTransitionError("Non-processing jobs cannot retain an active lease")
        if self.status in {"completed", "failed", "cancelled"} and self.completed_at is None:
            raise NewsJobTransitionError("Terminal jobs require completed_at")


def _aware(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise NewsJobTransitionError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _integer(value: int, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise NewsJobTransitionError(f"{name} must be an integer between {minimum} and {maximum}")
    return value


def _worker_id(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_WORKER_ID_LENGTH:
        raise NewsJobTransitionError("worker_id must be non-empty and at most 100 characters")
    if any((ord(char) < 32 and ord(char) != 9) or ord(char) == 127 for char in value):
        raise NewsJobTransitionError("worker_id cannot contain control characters")
    return value


def _bounded_error_text(value: str, name: str, maximum: int, *, required: bool) -> str:
    if not isinstance(value, str):
        raise NewsJobTransitionError(f"{name} must be text")
    if required and not value.strip():
        raise NewsJobTransitionError(f"{name} must be non-empty")
    if len(value) > maximum:
        raise NewsJobTransitionError(f"{name} exceeds {maximum} characters")
    if any((ord(char) < 32 and ord(char) != 9) or ord(char) == 127 for char in value):
        raise NewsJobTransitionError(f"{name} cannot contain unsafe control characters")
    return value


def _lease_seconds(value: int) -> int:
    return _integer(value, "lease_seconds", MIN_LEASE_SECONDS, MAX_LEASE_SECONDS)


def _retry_bounds(base: int, maximum: int) -> tuple[int, int]:
    base = _integer(base, "retry_base_seconds", MIN_RETRY_SECONDS, MAX_RETRY_SECONDS)
    maximum = _integer(maximum, "retry_max_seconds", MIN_RETRY_SECONDS, MAX_RETRY_SECONDS)
    if maximum < base:
        raise NewsJobTransitionError("retry_max_seconds must be >= retry_base_seconds")
    return base, maximum


def claim_job(state: NewsIngestionJobState, worker_id: str, now: datetime, lease_seconds: int = 300) -> NewsIngestionJobState | None:
    """Claim a due queued job or an expired processing lease; None means not claimable."""
    worker_id = _worker_id(worker_id)
    now = _aware(now, "now")
    lease_seconds = _lease_seconds(lease_seconds)
    due_queued = state.status == "queued" and (state.next_retry_at is None or state.next_retry_at <= now)
    expired_processing = state.status == "processing" and (
        state.lease_expires_at is None or state.lease_expires_at <= now
    )
    if not (due_queued or expired_processing) or state.attempts >= state.max_attempts:
        return None
    if state.lease_generation >= MAX_LEASE_GENERATION:
        raise NewsJobTransitionError("lease_generation exhausted")
    return replace(
        state, status="processing", worker_id=worker_id,
        attempts=state.attempts + 1, lease_generation=state.lease_generation + 1,
        heartbeat_at=now, lease_expires_at=now + timedelta(seconds=lease_seconds),
        next_retry_at=None,
    )


def _owns_live_lease(state: NewsIngestionJobState, worker_id: str, generation: int, now: datetime) -> bool:
    worker_id = _worker_id(worker_id)
    generation = _integer(generation, "lease_generation", 1, MAX_LEASE_GENERATION)
    now = _aware(now, "now")
    return (
        state.status == "processing" and state.worker_id == worker_id
        and state.lease_generation == generation
        and state.lease_expires_at is not None and state.lease_expires_at > now
    )


def heartbeat_job(state: NewsIngestionJobState, worker_id: str, generation: int, now: datetime, lease_seconds: int = 300) -> NewsIngestionJobState | None:
    now = _aware(now, "now")
    lease_seconds = _lease_seconds(lease_seconds)
    if not _owns_live_lease(state, worker_id, generation, now):
        return None
    return replace(state, heartbeat_at=now, lease_expires_at=now + timedelta(seconds=lease_seconds))


def complete_job(state: NewsIngestionJobState, worker_id: str, generation: int, now: datetime) -> NewsIngestionJobState | None:
    now = _aware(now, "now")
    if not _owns_live_lease(state, worker_id, generation, now):
        return None
    return replace(
        state, status="completed", completed_at=now, worker_id=None,
        lease_expires_at=None, heartbeat_at=None, next_retry_at=None,
    )


def fail_job(
    state: NewsIngestionJobState, worker_id: str, generation: int, now: datetime,
    error_code: str, error_message: str, *, retryable: bool = True,
    retry_base_seconds: int = 30, retry_max_seconds: int = 1800,
) -> NewsIngestionJobState | None:
    now = _aware(now, "now")
    if not _owns_live_lease(state, worker_id, generation, now):
        return None
    error_code = _bounded_error_text(error_code, "error_code", MAX_ERROR_CODE_LENGTH, required=True)
    error_message = _bounded_error_text(error_message, "error_message", MAX_ERROR_MESSAGE_LENGTH, required=False)
    if not isinstance(retryable, bool):
        raise NewsJobTransitionError("retryable must be boolean")
    base, maximum = _retry_bounds(retry_base_seconds, retry_max_seconds)
    retry = retryable and state.attempts < state.max_attempts
    common = dict(
        worker_id=None, lease_expires_at=None, heartbeat_at=None,
        last_error_at=now, error_code=error_code, error_message=error_message,
    )
    if retry:
        delay = min(base * (2 ** max(state.attempts - 1, 0)), maximum)
        return replace(state, status="queued", next_retry_at=now + timedelta(seconds=delay), **common)
    return replace(
        state, status="failed", completed_at=now, next_retry_at=None, **common,
    )


def recover_expired_job(state: NewsIngestionJobState, now: datetime) -> NewsIngestionJobState | None:
    """Recover one expired processing lease; persistence adapter scans/locks candidates."""
    now = _aware(now, "now")
    if state.status != "processing" or state.lease_expires_at is None or state.lease_expires_at > now:
        return None
    exhausted = state.attempts >= state.max_attempts
    common = dict(
        worker_id=None, lease_expires_at=None, heartbeat_at=None,
        last_error_at=now,
        error_code="LEASE_EXPIRED_MAX_ATTEMPTS" if exhausted else "LEASE_EXPIRED",
        error_message=(
            "Worker lease expired and maximum attempts were exhausted."
            if exhausted else "Worker lease expired before job completion."
        ),
    )
    if exhausted:
        return replace(state, status="failed", completed_at=now, next_retry_at=None, **common)
    return replace(state, status="queued", next_retry_at=now, **common)
