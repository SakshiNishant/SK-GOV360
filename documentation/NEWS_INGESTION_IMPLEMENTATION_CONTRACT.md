# SK-GOV360 News Ingestion — Source-Only Implementation Contract

**Status:** PostgreSQL queue/adapter/scheduler implementation complete. Alembic revision `a91d7e4c2b60` is applied only to isolated `sk_gov360_test`; the main database is untouched and the production worker remains disabled.

## Processing path

1. An administrator-approved RSS/Atom URL is supplied to the hardened fetcher.
2. DNS A/AAAA results are validated as a complete set; connections use validated literal IP addresses.
3. Redirects are bounded and every target is revalidated.
4. Response status, content type, byte count and total wall-clock duration are bounded.
5. RSS 2.0 / Atom 1.0 XML is parsed without network access or external entity resolution.
6. Fetch provenance is retained separately from article body content.
7. The worker processes one claimed job under worker ownership and lease-generation fencing.
8. Candidate builder maps validated items into the existing NewsItem shape, requiring explicit source, actor, constituency and optional area IDs.

## Security and data invariants

- URL normalization is not SSRF protection; only the hardened fetch transport is permitted for remote feed retrieval.
- No credentials, cookies, environment secrets, or arbitrary headers are accepted from a feed source.
- The full DNS answer set must pass public-address validation; mixed public/private answers are rejected.
- Redirect count, response bytes, and total elapsed time are bounded.
- XML input is UTF-8 only; NUL/invalid UTF-8 and XML DTD/entity declarations are rejected.
- Canonical URLs are globally deduplicated in accordance with the current NewsItem model.
- Published timestamps must be timezone-aware.
- NewsItem candidate language is explicitly supplied from approved source configuration; no language is guessed from text.
- Constituency and area are explicit inputs. The ingestion layer must not infer geographic scope from article text.
- Canonical URLs are capped at the existing 2,048-character model limit; headline length is capped at 500 characters.
- Error messages stored by the worker are bounded safe codes/messages, not raw exception text.

## Worker adapter contract

The worker exposes one adapter boundary implemented by PostgresNewsIngestionStore. It provides atomic:
- claim with due-time and expired-lease handling;
- heartbeat guarded by job ID, worker ID and lease generation;
- idempotent NewsItem insertion and provenance persistence;
- completion/failure transitions guarded by the same lease generation;
- retry/backoff and terminal-failure handling.

A stale worker must never write or complete a job after its lease is lost. The PostgreSQL adapter commits NewsItem/provenance changes and the terminal job transition in one transaction whose lease fencing is rechecked at write time.

## Implemented but not production-activated

- PostgreSQL is the selected durable queue: database row locking with SKIP LOCKED; no external broker.
- ORM records and Alembic migration for jobs, fetch attempts and observations exist; migration is applied only to isolated `sk_gov360_test`, not the main database.
- A SQLAlchemy adapter implements enqueue, claim, heartbeat, atomic completion, failure/retry, lease recovery and cancellation.
- A standalone scheduler/worker entry point exists, is not part of FastAPI startup, and remains disabled by default.
- No live feed URLs are fetched as part of tests.
- No social-platform scraping is implemented; future integrations require official authorized APIs and a separate review.
- No language detection, AI classification, issue grouping, or automated political analysis is performed.
- No automatic constituency assignment is performed.

## Production activation prerequisites

1. Review and approve the production/main-database migration plan, backup, rollback and least-privilege grants.
2. Approve retention duration and operational job/provenance visibility permissions.
3. The isolated test database migration is already applied and verified; any production migration requires separate explicit authorization.
4. The isolated PostgreSQL concurrency/rollback suite has passed 12/12 tests.
5. Complete security review and controlled deployment approval before enabling the standalone worker.

## Historical focused validation (before PostgreSQL adapter verification)

Focused database-free tests cover parser, fetch security, fetch contracts, pipeline provenance, candidate mapping, worker lease behavior, retry lifecycle and existing News Monitoring behavior. The current focused suite result is recorded in the active development conversation; no live database state is inferred from those tests.


## Persistence integration seam - historical review finding (superseded by PostgreSQL adapter implementation)

The queue-neutral worker passes a fetched `RSSIngestionPreview` and the candidate builder output together to the single `NewsIngestionJobStore.complete(job, preview, candidates)` adapter boundary. A production adapter must not mark a job completed after fetch/parse alone: it must persist items plus fetch provenance idempotently using trusted, persisted ingestion context (approved source language, constituency/area scope, and initiating/authorized actor), and transition the job to completed in the same transaction. The job/source schema must define where that context comes from before an adapter is implemented; do not infer constituency, area, actor, or language from article text or untrusted feed metadata. The final transaction must re-check the live `(job_id, worker_id, lease_generation)` lease before any durable item/provenance writes, and a stale lease must roll back all writes.

This was an intentional integration blocker at the time of the original review. It has since been resolved by the PostgreSQL adapter and isolated database-backed acceptance suite recorded below.

## Latest focused validation

Database-free News Monitoring and RSS ingestion regression: **97 passed** (including explicit exponential retry/backoff cap cases). No database was accessed and no migration was applied.


## Candidate contract hardening — 2026-12-11

The candidate builder now rejects non-string/unsupported language values, non-tuple or oversized preview item collections (maximum 100), invalid headline/summary types, and non-datetime published values. It bounds headline to 500 characters and summary to 4,000 characters, while retaining explicit UUID scope/actor requirements and timezone-aware publication dates. Latest focused database-free News Monitoring/RSS regression: **104 passed**. Python compilation and documentation whitespace checks passed. No database was accessed and no migration was applied.


## Lifecycle diagnostic hardening — 2026-12-11

The pure job lifecycle contract now bounds worker identifiers to 100 characters, error codes to 100 characters, and diagnostic messages to 500 characters. It rejects empty error codes and unsafe control characters in worker/error fields. These checks apply both when constructing lifecycle state and when recording a failure transition. Focused database-free News Monitoring/RSS regression after this change: **110 passed**; Python compilation passed. No database connection or migration application was performed.


## Worker-to-candidate integration boundary — 2026-12-11

The queue-neutral worker now requires a trusted job context snapshot: source ID, constituency ID, optional area ID, captured-by actor ID, and source language, in addition to job ID, feed URL, worker ID, and lease generation. The worker maps parsed feed entries through the candidate builder and passes both the validated preview and immutable candidate tuple to the store's atomic completion method. Candidate-contract failures are permanent and use a fixed safe error code/message; raw parser, feed, and candidate exception text is not persisted.

The store adapter's completion operation is responsible for one transaction that (1) locks/revalidates the current job lease using job ID, worker ID, and lease generation, (2) confirms source activity and trusted scope/actor references, (3) persists fetch provenance, (4) inserts NewsItem rows idempotently under the global canonical URL uniqueness rule, (5) records observations for already-existing canonical URLs without overwriting original NewsItem attribution/scope, and (6) marks the job completed. If lease ownership is lost or any persistence step fails, it must not commit partial NewsItem/provenance writes. Network fetch remains outside the database transaction.

At the time of this historical update, no SQLAlchemy adapter or queue backend had been added. The subsequent PostgreSQL adapter implementation and isolated test evidence supersede this status.

## Additional input-boundary hardening — 2026-12-11

The RSS/Atom parser now accepts UTF-8 XML only (including a UTF-8 BOM), rejects NUL-containing payloads and invalid UTF-8 before scanning for DTD/entity declarations, and continues to reject DTD/entity declarations. This closes the encoding-based bypass in which UTF-16/UTF-32 bytes could evade the ASCII byte-pattern guard. Feed entries whose canonical URL exceeds the existing NewsItem 2,048-character storage limit are skipped before candidate creation; the candidate builder independently rejects an over-limit URL supplied through any other caller. This keeps parser and persistence contracts aligned.

Focused database-free regression across the nine News Monitoring/RSS test files after this hardening: **117 passed**. Python compilation and targeted diff whitespace checks passed. No database connection, migration, scheduler, or worker runtime was used.
## Adapter contract consolidation - historical status before persistence implementation

The candidate module remains a pure mapping/validation layer. The unused parallel persistence protocol was removed so there is one authoritative adapter boundary: NewsIngestionJobStore.complete(job, preview, candidates). The PostgreSQL implementation of this boundary is recorded in the later adapter update.

## PostgreSQL adapter implementation update — 2026-12-11

The store validates that completion candidates are exactly reproducible from the validated preview and immutable claimed context, and rejects a preview whose requested feed URL differs from the claimed job. Enqueue and operator cancellation audit events retain the accountable user ID. Persistence-context failures are classified as permanent worker failures rather than consuming retries. The opt-in PostgreSQL suite includes claim contention, lease fencing, cross-source duplicate URL observations, source-deactivation behavior, cancellation, actor validation, retry exhaustion, concurrent duplicate URL writes, and transaction rollback after an injected audit failure. The suite is not run unless explicitly enabled against the guarded isolated test database.


## Final isolated verification - 2026-12-11

- Applied Alembic revision a91d7e4c2b60 to sk_gov360_test only; verified it as the current head.
- PostgreSQL concurrency/transaction suite: **12 passed**.
- Combined unit, integration and PostgreSQL suite: **774 passed, 7 skipped**.
- Backend compileall: passed.
- Scheduler disabled-startup guard: passed; the worker remains disabled.
- No live feed fetch, main-database connection/migration, production scheduler startup, or Git commit/push occurred.
- Remaining production gates: main-database migration approval, retention policy, operational read permissions, monitoring/alerting, security review and controlled deployment.
