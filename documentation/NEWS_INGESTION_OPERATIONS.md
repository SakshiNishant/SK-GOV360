# SK-GOV360 News Monitoring — RSS Queue Operations

## Current implementation boundary

- Queue backend: PostgreSQL-native durable jobs; claim uses row locking with `FOR UPDATE SKIP LOCKED`.
- Worker: one feed per worker iteration, 300-second lease, 60-second heartbeat, bounded retries.
- Scheduler: standalone process; it is not started by FastAPI.
- Default safety state: `NEWS_INGESTION_WORKER_ENABLED=false`.
- Alembic revision: `a91d7e4c2b60`; applied and verified in isolated `sk_gov360_test` only. Not applied to the main `sk_gov360` database.
- No external broker, Redis service, automatic feed crawler, social scraper, or AI classification is part of this implementation.

## Enqueue and cancel

An authorized user with `news_monitoring.manage` enqueues a source using:

`POST /api/v1/news-monitoring/sources/{source_id}/ingestion-jobs`

Request fields:
- `constituency_id` (required)
- `area_id` (optional; must belong to the active constituency)
- `max_attempts` (1–20; default 3)

The authenticated user is stored as both requester and accountable capture actor. Source language, feed URL, and geographic context are snapshotted at enqueue time. The source must be active.

Cancel an active job using:

`POST /api/v1/news-monitoring/ingestion-jobs/{job_id}/cancel`

Both operations require the existing News Monitoring manage permission. Job/provenance read endpoints are deliberately not exposed until a separate operational read-permission policy is approved.

## Source deactivation behavior

- New jobs cannot be enqueued for an inactive source.
- Queued jobs for an inactive source are cancelled when the queue is polled.
- A job already fetching is not allowed to persist if the source has become inactive by the final transaction.
- Language and actor/scope snapshots are immutable for a job; a changed source configuration requires a new job.

## Review and isolated test procedure

Verification completed on 2026-12-11: revision `a91d7e4c2b60` was applied only to `sk_gov360_test`; Alembic reports that revision as the current head. The main `sk_gov360` database was not connected to or modified. The guarded PostgreSQL acceptance suite passed **12/12 tests**.

PostgreSQL tests remain opt-in and hard-check the database name:

```powershell
$env:SK_GOV360_RUN_NEWS_INGESTION_PG_TESTS = "1"
$env:PYTHONPATH = "$PWD;$PWD\backend"
.\.venv\Scripts\python.exe -m pytest -q tests\postgres\test_news_ingestion_queue.py
```

They do not create schemas or apply migrations. Without the opt-in variable, these tests are skipped and no PostgreSQL connection is opened by the News ingestion test module.

## Start the standalone worker — deployment approval required

Only after the migration is reviewed and applied to the intended database, isolated PostgreSQL tests pass, retention and operational permissions are approved, and deployment is authorized:

```powershell
$env:NEWS_INGESTION_WORKER_ENABLED = "true"
$env:PYTHONPATH = "$PWD;$PWD\backend"
.\.venv\Scripts\python.exe -m app.services.news_ingestion_scheduler --concurrency 1 --poll-seconds 5
```

Stop with Ctrl+C. The scheduler handles Ctrl+C/termination, cancels its worker loops, and leaves unfinished jobs recoverable through lease expiry. Do not start multiple scheduler instances until concurrency and connection-pool sizing are reviewed.

## Remaining production gates

1. Explicitly authorize and review any production/main-database migration separately; the main database remains untouched.
2. Approve retention durations for jobs, fetch attempts and observations.
3. Approve separate operational read permissions and monitoring/alerting.
4. Complete production security review, deployment configuration and controlled release approval.

The isolated PostgreSQL acceptance suite passed 12/12; the combined unit/integration/PostgreSQL regression passed 767 tests with 7 skips. The scheduler startup guard was verified to refuse startup while `NEWS_INGESTION_WORKER_ENABLED=false`. The worker remains disabled and no live feed was fetched.

No retention purge is implemented. Do not delete source, job, fetch-attempt, observation, or NewsItem history until an approved retention and legal-rights policy exists.


### Test data handling

The guarded PostgreSQL suite uses unique per-run prefixes and leaves its audit-linked fixtures in the disposable `sk_gov360_test` database. It does not request DELETE privileges or weaken append-only audit controls. Use a freshly provisioned isolated test database for a clean run; never repoint the suite to the main database.
