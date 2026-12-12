# SK-GOV360 News Ingestion — Database Design Proposal

**Status:** PostgreSQL-native implementation exists (ORM, durable queue adapter, standalone scheduler, and Alembic migration). Revision `a91d7e4c2b60` is applied and verified only in isolated `sk_gov360_test`; it is not applied to main `sk_gov360`. Runtime remains disabled. This document retains the design rationale and acceptance gates.

## 1. Design goals

- Reuse the existing research.news_sources and research.news_items contracts without changing their current behavior.
- Keep feed scheduling/job lifecycle independent of a selected queue vendor.
- Make every job's constituency, optional area, language, and accountable actor explicit and immutable for that job attempt series.
- Preserve fetch provenance and multi-source observations even though news_items.canonical_url is globally unique.
- Make completion, item insertion, provenance persistence, and lease release one atomic transaction.
- Make duplicate processing safe and stale workers incapable of committing data.
- Store metadata only; never copy full feed XML or article body into provenance tables.

## 2. Current model constraints that the design must respect

research.news_sources has source type, name, canonical URL, approved language, active flag, creator and created timestamp. It does not currently define a constituency, area, or an automatic capture actor.

research.news_items requires source_id, canonical URL, headline, language, constituency, and capture actor. area_id is optional but constrained to belong to the same constituency. Canonical URL is globally unique, not unique per source. Headline is limited to 500 characters and language to mr, hi, en, or unknown.

Consequences:
- Do not infer scope or actor from feed content.
- Do not assume news_sources.created_by_id is the actor for every later automated capture.
- A repeated URL from a second feed must not overwrite the original NewsItem's source, actor, scope, headline, or status.
- A separate observation/provenance relation is needed to retain evidence that multiple feeds reported the same URL.

## 3. Proposed logical records

### A. research.news_ingestion_jobs

One durable scheduled/manual ingestion request. Proposed fields:

- id UUID primary key.
- source_id FK to research.news_sources.id, RESTRICT.
- requested_by_id FK to core.users.id, RESTRICT; the authorized user who scheduled the job.
- captured_by_id FK to core.users.id, RESTRICT; explicit accountable actor used when a new NewsItem is first created. This is captured at enqueue time, not guessed by the worker.
- constituency_id FK to constituency.constituencies.id, RESTRICT.
- area_id optional composite FK (constituency_id, area_id) to constituency.areas, RESTRICT.
- language constrained to mr, hi, en, unknown; copied from approved source configuration at enqueue time, with an explicit authorized override only if product policy allows it.
- status: queued, processing, completed, failed, cancelled.
- attempts, max_attempts, lease_generation with bounded integer checks.
- worker_id, lease_expires_at, heartbeat_at nullable outside processing.
- next_retry_at, completed_at, last_error_at, bounded error_code, safe error_message.
- created_at, updated_at.

Recommended indexes:
- Partial due-work index on (next_retry_at, created_at, id) where status is queued.
- Partial expired-lease index on (lease_expires_at, created_at, id) where status is processing.
- (source_id, created_at DESC) for source history.
- (constituency_id, status, created_at DESC) for operational views.

The scope and actor fields are immutable after enqueue except through a separately authorized cancellation/requeue workflow that creates a new job. A source deactivation should prevent new jobs; policy must explicitly decide whether already queued jobs are cancelled or allowed to finish.

### B. research.news_fetch_attempts

One row per successful HTTP fetch attempt, not per job. Proposed fields:

- id UUID primary key.
- job_id FK to news_ingestion_jobs.id, RESTRICT.
- lease_generation positive integer; unique with job_id.
- requested_url, final_url bounded to 2048 characters.
- fetched_at timezone-aware timestamp.
- http_status constrained to 200 for accepted feed fetches.
- normalized content_type, redirect_count bounded to the configured redirect maximum.
- optional bounded etag and last_modified validators.
- created_at.

Do not store raw response bytes, authorization headers, cookies, DNS data that could expose internal network details, or raw exception text. If failed fetch diagnostics are required later, use safe error codes on the job and separately reviewed structured metadata.

### C. research.news_item_observations

One row linking a fetched feed item observation to a canonical NewsItem. This resolves the current global URL uniqueness constraint without overwriting first-capture attribution. Proposed fields:

- id UUID primary key.
- fetch_attempt_id FK to news_fetch_attempts.id, RESTRICT.
- news_item_id FK to research.news_items.id, RESTRICT.
- source_id FK to research.news_sources.id, RESTRICT.
- canonical_url bounded to 2048 characters.
- observed_at timezone-aware timestamp.
- unique (fetch_attempt_id, canonical_url).
- index (source_id, observed_at DESC) and (news_item_id, observed_at DESC).

An observation records that a source/feed exposed a URL; it does not assert that the source authored the linked article. Existing NewsItem content and first-capture metadata remain unchanged on duplicate URL conflict. Any future merge/update policy must be separately designed and audited.

## 4. Atomic transaction and lease-fencing algorithm

### Claim

1. Start a short database transaction.
2. Select one due queued job or expired processing job using FOR UPDATE SKIP LOCKED, deterministic order, and bounded batch selection.
3. Re-check source is active and policy allows processing of this already-enqueued job.
4. Increment attempts and lease_generation; set status, worker_id, heartbeat and lease expiry.
5. Commit and return only the immutable job context required by the worker.

### Heartbeat

Update only where job ID, processing status, worker ID, generation and unexpired lease all match. Return success only for exactly one updated row. A zero-row update means lease lost.

### Successful completion

1. Fetch and parse outside the database transaction.
2. Start one short transaction and lock the job row.
3. Re-check processing, worker ID, generation and lease expiry against database UTC time. If any check fails, roll back and discard the result.
4. Validate that the source is still eligible under the chosen source-deactivation policy and validate constituency/area relationships.
5. Insert one news_fetch_attempts record.
6. For each parsed item, insert research.news_items using ON CONFLICT (canonical_url) DO NOTHING. Never update an existing row as part of duplicate handling.
7. Resolve the canonical NewsItem row (new or existing) and insert news_item_observations with ON CONFLICT (fetch_attempt_id, canonical_url) DO NOTHING.
8. Mark the job completed and clear worker/lease/heartbeat/retry fields.
9. Commit once. Any exception rolls back NewsItems, attempt provenance, observations, and completion together.

The lease check must happen before durable inserts while the job row remains locked until commit. Heartbeats for that job will serialize behind the row lock; keep the transaction short and do not perform network calls while holding it.

### Failure and recovery

- Use the existing lifecycle contract for retryable/permanent classification and exponential backoff with a configured cap.
- Persist only safe bounded error codes/messages.
- Failure updates must use the same job/worker/generation/live-lease predicate.
- Expired leases are recovered in bounded batches with SKIP LOCKED; exhausted jobs become terminal failed, otherwise they return to queued.
- Cancellation must be a fenced state transition and must not permit a worker to complete afterward.

## 5. Idempotency and concurrency

- news_items.canonical_url remains the global idempotency key for first capture.
- news_item_observations(fetch_attempt_id, canonical_url) is unique to prevent duplicate observations in one fetch attempt.
- news_fetch_attempts(job_id, lease_generation) is unique to prevent duplicate attempt provenance for one lease generation.
- Concurrent workers cannot claim the same due job because claims lock rows with SKIP LOCKED.
- A reclaimed job increments lease_generation. Old workers cannot heartbeat, fail, or complete using an earlier generation.
- A stale worker must not insert any NewsItem, attempt or observation. The final transaction verifies the current lease before all inserts.

## 6. Data retention and access-control review

Before migration approval, define retention periods for job rows, successful fetch provenance, and item observations. Do not cascade-delete referenced NewsItems or sources. If retention requires deletion, define an audited anonymization/retention process first.

The app role should receive only required schema usage and table privileges. Worker identity must not gain broad schema ownership or migration privileges. API reads must remain governed by existing constituency scope checks. Operational job/provenance endpoints require a separate permission decision; do not expose raw fetch internals to ordinary Viewer roles.

Audit events should record enqueue, cancel, retry override, and administrative source changes without storing article bodies, feed XML, secrets, or citizen case data.

## 7. Decision record - resolved implementation choices and remaining policy gates

- RESOLVED: PostgreSQL-native queue polling with FOR UPDATE SKIP LOCKED; standalone scheduler outside FastAPI startup.
- RESOLVED: inactive sources cannot enqueue; queued jobs are cancelled and in-flight jobs cannot persist after source deactivation is observed at completion.
- RESOLVED: source language is snapshotted at enqueue; no per-job override is exposed.
- RESOLVED: scheduling requires news_monitoring.manage; the authenticated requester is stored as both requester and accountable capture actor.
- PENDING: retention durations, operational job/provenance read permissions, monitoring and alerting.
- RESOLVED FOR THIS RELEASE: manual capture remains a separate evidence path; RSS fetch observations are recorded by the ingestion adapter.

This document records the selected PostgreSQL queue and the source implementation. Production worker activation remains disabled pending the gates below.

## 8. Implementation sequence after approval

1. Reconcile this proposal with Master Architecture, Database Dependency Map, Module Integration Matrix, and the existing audit/RBAC contracts.
2. Finalize source-deactivation, actor, language, retention, and permission policies.
3. Add ORM models and one source-only Alembic migration with explicit grants and reversible downgrade.
4. Add pure adapter contract tests and PostgreSQL integration tests for claim contention, lease expiry, stale-worker rollback, duplicate canonical URLs, observation uniqueness, and full transaction rollback.
5. Implement the SQLAlchemy repository/adapter using the established worker session factory; keep network fetch outside transactions.
6. Add a separate worker entry point only after DB-backed tests and security review pass.
7. Do not enable scheduled production ingestion until controlled deployment approval.


## Static review addendum — source language constraint

The current NewsSource Pydantic API schema restricts the language field to mr, hi, en, or unknown, but the existing NewsSource ORM model and base migration do not define a corresponding database CHECK constraint. The job-table proposal must include its own language CHECK constraint, and a future hardening migration for the existing source table may be considered separately. Until that is reviewed and applied, source-language validity is guaranteed at the current API boundary, not by the existing database constraint. Do not silently treat the migration as already enforcing it.


## Worker claim context snapshot

A future claim_next adapter must return the following trusted values from the persisted job/source records, never from RSS content: source_id, constituency_id, optional area_id, captured_by_id, and a validated source-language snapshot (mr, hi, en, unknown). captured_by_id represents the authenticated actor who requested/authorized the ingestion job; it must not be replaced by a service account merely because a background worker performs the fetch. The source language is copied at job creation so later source edits do not silently change the interpretation of an already queued job. The worker passes this context to the candidate builder, and the adapter must revalidate that the source remains active and that the actor and geographic scope remain valid at commit time.

The worker completion contract now receives the validated preview and the candidate tuple together. The persistence adapter must not implement this as independent item inserts followed by a separate completion update; lease fencing, fetch provenance, idempotent NewsItem inserts, observation records, and completion status must be one atomic transaction.


## 9. Historical read-only reconciliation before isolated PostgreSQL migration

This section is a historical source-only snapshot from before the isolated migration was applied.

### Confirmed alignments

- The ORM and migration both define the global unique constraint on news_items.canonical_url and the composite constituency/area foreign key.
- NewsItem headline and language checks align with the candidate builder's supported language values and 500-character headline ceiling.
- The current API schema explicitly constrains NewsSource and NewsItem language to mr, hi, en, or unknown.
- The repository's geography validator checks active constituency and active area ownership before manual capture. The future ingestion adapter must perform equivalent checks inside the final transaction, not rely on the earlier claim snapshot alone.
- Existing list_items applies constituency/record scope predicates before limit/offset and fails closed when no applicable grants exist. Any future job/provenance endpoints need their own explicit scope policy; existing NewsItem list scope is not automatic authorization for job records.

### Gaps and required adapter behavior

1. **NewsSource language database constraint:** API validation exists, but NewsSource ORM and migration do not define a database CHECK for language. The ingestion job must validate its language snapshot independently. A separate source-table hardening migration is a later, separately reviewed change.
2. **Global canonical URL collision:** manual capture currently performs a read-before-insert check, while the database unique constraint is the final concurrency guard. A future ingestion adapter must use conflict-safe insertion and resolve the existing NewsItem without overwriting its original source, scope, actor, headline, or status; it must then record the new feed observation.
3. **Source activation race:** manual capture rejects inactive sources at request time. Background processing can outlive that check. The final completion transaction must re-check source eligibility while holding the job's lease-fenced transaction. Whether queued jobs survive source deactivation remains an explicit product decision.
4. **Scope revalidation:** candidate context is validated as UUIDs in the pure worker layer, which cannot establish that database rows remain active or related. The adapter must revalidate active source, active constituency, optional area membership/activity, and the accountable actor before inserting any candidate.
5. **Atomicity boundary:** current NewsMonitoringRepository offers individual add/flush methods and does not implement ingestion jobs, fetch provenance, observations, or lease fencing. It is not a valid worker adapter as-is. Do not call its add_item repeatedly and then mark a job completed in a separate transaction.
6. **Uniqueness race in manual API:** the preflight get_item_by_url check improves the normal 409 response but cannot prevent concurrent requests from racing. The database unique constraint remains authoritative; future hardening may translate the resulting integrity conflict into a controlled 409. This is separate from the ingestion adapter's ON CONFLICT strategy.
7. **No queue runtime exists in the inspected boundary:** current files provide the pure worker contract and existing manual capture repository only. No durable job model, queue adapter, fetch-attempt model, observation model, or worker entrypoint was found in these inspected files.

### Gate before implementation

Do not implement the SQLAlchemy adapter or apply a migration until queue mechanism, source-deactivation behavior, actor/scope policy, language snapshot rules, retention, and operational permissions are approved. First implementation must add database-backed tests for unique URL contention, observation idempotency, source deactivation during fetch, area/constituency revalidation, stale lease fencing, and transaction rollback.

## 10. Adapter acceptance-test matrix - requirements; execution evidence is in Section 12

These are mandatory PostgreSQL-backed acceptance cases for the future adapter. They are design requirements, not tests currently implemented or run.

| Area | Setup / concurrency condition | Required assertion |
|---|---|---|
| Claim contention | Two workers request the same due job concurrently | Exactly one receives the active lease; the other receives no claim or a different job |
| Lease generation | Worker A lease expires and worker B reclaims the job | Generation increments; A cannot heartbeat, fail, complete, or persist |
| Heartbeat boundary | Heartbeat races with lease expiry/reclaim | Exactly one fenced transition wins; no stale lease is revived |
| Duplicate URL, same attempt | Same canonical URL appears more than once in one feed | One NewsItem candidate/write and one observation for that fetch attempt |
| Duplicate URL, separate sources | Two sources report the same canonical URL | One globally unique NewsItem; separate source observations; original NewsItem attribution/scope/status unchanged |
| Concurrent URL insert | Two valid jobs attempt the same canonical URL concurrently | Unique constraint resolves the race; both valid observations are retained without overwriting NewsItem |
| Source deactivation | Source is deactivated after fetch begins but before completion | Behavior matches the explicitly approved deactivation policy; final transaction always re-checks eligibility |
| Scope revalidation | Area is deactivated or no longer belongs to the job constituency before completion | Entire completion transaction rolls back; no NewsItem, attempt, or observation persists |
| Actor revalidation | Account/actor becomes inactive or otherwise invalid before completion | Entire completion transaction rolls back; no service-account substitution |
| Transaction rollback | Force an error after provenance or item insertion but before job completion | No partial attempt, NewsItem, observation, or completed status remains |
| Cancellation race | Cancellation races with worker completion | One fenced transition wins; cancelled job cannot later complete |
| Retry exhaustion | Retryable failures reach max_attempts | Job becomes terminal failed; no further claim is possible |
| Retention and permissions | Apply approved retention and app-role grants | Only approved rows/metadata are retained; ordinary viewers cannot inspect operational internals |

### Required test fixtures and observability

- Use isolated PostgreSQL test databases only; never point tests at the developer or production database.
- Run concurrency tests with independent sessions/connections and synchronization barriers, not sequential mocks.
- Assert both final row contents and absence of partial rows after rollback.
- Assert all transitions include the expected job ID, worker ID, lease generation, status and database-time lease predicate.
- Capture request/job correlation IDs and safe error codes only; never assert or log raw feed bodies, secrets, cookies, DNS answers, or raw exception messages.
- Include explicit tests for canonical URL length (maximum 2,048), UTF-8-only XML, bounded feed bytes/items, and redirect target revalidation at the pure/security layer.

### Implementation gate

The matrix was originally a design gate. Its PostgreSQL acceptance cases have now been executed successfully in the isolated test database; production activation remains separately gated.

## 11. Source implementation update - pre-isolated-DB application snapshot

The proposal has been implemented as source-only artifacts:
- ORM records: `backend/app/models/news_ingestion.py`.
- PostgreSQL durable queue and transactional adapter: `backend/app/repositories/news_ingestion.py`, using `FOR UPDATE SKIP LOCKED`, lease-generation fencing, conflict-safe canonical URL insertion, and fetch-attempt/item-observation persistence.
- Alembic revision a91d7e4c2b60 adds the job, fetch-attempt and observation tables and least-privilege app-role grants. It was subsequently applied only to isolated sk_gov360_test; see Section 12.
- Standalone scheduler: `python -m app.services.news_ingestion_scheduler`; it is not imported by FastAPI startup and refuses to run unless `NEWS_INGESTION_WORKER_ENABLED=true`.
- PostgreSQL integration suite: `tests/postgres/test_news_ingestion_queue.py`, opt-in only after a human-reviewed migration in the isolated `sk_gov360_test` database. It never applies migrations and has a hard database-name guard.

Conservative source policy implemented: source deactivation cancels queued jobs and prevents an in-flight job from committing; source language and actor/geographic context are snapshotted at enqueue; requester and accountable capture actor are explicitly stored; no automatic language or constituency inference is used. Retention duration and operational job-view permissions remain deployment policy gates. The API exposes enqueue/cancel under the existing `news_monitoring.manage` permission and exact constituency scope. Production activation, database migration application, and live-feed fetching remain disabled pending review.


## 12. Latest implementation and isolated PostgreSQL verification ? 2026-12-11

The PostgreSQL adapter, durable queue, enqueue/cancel API operations, and standalone scheduler are implemented. The migration was applied to the isolated `sk_gov360_test` database only; Alembic current revision is `a91d7e4c2b60 (head)`. No connection or migration was made to the main `sk_gov360` database.

The real PostgreSQL acceptance suite passed **12/12 tests**, covering concurrent claims, lease-generation fencing, duplicate canonical URLs across sources, concurrent duplicate insertion, source and area deactivation, inactive actors, cancellation, retry exhaustion, and atomic rollback. The area-deactivation test uses the migration role only for the administrative state change; the application worker role was not granted additional UPDATE privileges on constituency areas. The adapter re-reads area activity using the app role's existing read permission.

Combined unit, integration, and PostgreSQL regression: **774 passed, 7 skipped**. Python compilation passed. Two expected warnings came from tests that deliberately construct duplicate DOCX ZIP entries. A pre-existing stray character in `tests/unit/test_document_worker.py` was corrected so the complete test suite could be collected.

The scheduler was verified to refuse startup when `NEWS_INGESTION_WORKER_ENABLED=false`. It remains disabled; no live feed was fetched. Production migration/deployment, retention periods, operational job/provenance read permissions, monitoring and release approval remain pending.
