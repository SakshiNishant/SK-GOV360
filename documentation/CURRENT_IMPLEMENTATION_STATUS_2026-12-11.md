# SK-GOV360 ? Current Implementation Status (2026-12-11)

## Verified source state

- FastAPI OpenAPI import succeeds: 75 paths, including scoped Office Task–Grievance links and manual follow-up endpoints.
- Backend unit/integration regression: 795 passed, 7 skipped (2 expected duplicate-ZIP-fixture warnings).
- Office Tasks focused regression: 32 passed across service and route tests, including independent Grievance scope checks, link/unlink authorization, follow-up create/update storage-failure handling (503 + rollback), audit metadata, manual scheduling/state transitions, closed-task guard, completion timestamp, assignee removal history and timezone-aware date validation.
- Frontend regression: 17 files, 43 tests passed; includes Office Task detail, Grievance-link and Follow-up API coverage.
- TypeScript/Vite production build and ESLint passed.
- Alembic source head: `f8b2d4e6a910`; isolated test DB previously applied only through `a91d7e4c2b60`.

## Implemented in source

- Constituency, Department Directory, Grievance, Office Tasks (including source-only reference links to Grievances), Development Works, Documents/AI processing, News Monitoring/RSS, Issue Monitoring, Social Content Approval, Analytics and AI Situation Analysis.
- Office Task–Grievance links store only the task/grievance IDs, actor and timestamp; require both module permissions and independent Grievance case-scope checks; enforce exact constituency/area/department match; do not copy citizen contact, narrative or resolution data. Contract: `documentation/OFFICE_TASK_GRIEVANCE_LINK_CONTRACT.md`.
- Manual Office Task follow-ups support timezone-aware scheduling, optional active assignee, and one-way open→completed/cancelled transitions with audit. They do not trigger notifications or automatic escalation. Contract: `documentation/OFFICE_TASK_FOLLOW_UP_CONTRACT.md`.
- WhatsApp Cloud API adapter added for approved server-rendered templates only; validates E.164 recipients, hides access tokens from representations and blocks automatic retry on ambiguous provider outcomes. Adapter is not yet wired to a durable delivery worker. Readiness gates: `documentation/NOTIFICATION_DELIVERY_READINESS.md`.
- Shared RBAC, geography/organization scopes, audit logging, API contracts and Marathi/Hindi/English dictionaries.
- Social Content revision UX was corrected to preserve the constituency and load immutable versions before allowing edits; regression test added.
- Corrupted translation placeholders in Marathi/Hindi dictionaries now fall back to readable English instead of rendering question marks. Proper localization of those affected labels remains a content task.

## Not production-ready / approval required

- Additional migrations after `a91d7e4c2b60`, including `f7a1c3d9e520` and `f8b2d4e6a910`, are source-only and not applied to any DB during this work.
- Main DB, production deployment, production secrets, worker/scheduler activation, live RSS fetch, external social publication and outbound notifications remain disabled.
- User has explicitly approved proceeding with the notification delivery process. Actual delivery remains technically gated until a verified recipient/consent ledger, Meta credentials, approved templates, delivery-state migration, worker and isolated PostgreSQL acceptance are in place.
- Issue evidence links remain disabled until source-record permission revalidation is implemented.
- Retention, citizen-data lifecycle, key recovery, issue taxonomy/classification, AI data tier and external publication policies still require their respective approvals.
- Authenticated browser E2E with isolated identity and PostgreSQL acceptance for all new modules remain pending.

## Repository safeguards

No main DB access or migration was performed. No Git staging, commit, push, reset or cleanup was performed. Existing user changes and untracked files were preserved.


## Notification consent ledger continuation — 2026-12-11

- Added append-only `research.notification_consent_records` model and migration source `f9c3e7a1b620` (parent `f8b2d4e6a910`).
- Added read-only consent ledger repository with latest-record, expiry-aware, fail-closed consent evaluation.
- App role grants are SELECT/INSERT only to preserve evidence history; no update/delete grant.
- Added seven focused unit tests covering missing, allowed, expired, denied, revoked, unknown status and data minimization.
- Notification focused suite: 22 passed.
- Full backend unit + integration suite: 802 passed, 7 skipped, 2 expected duplicate-ZIP fixture warnings.
- Alembic source head is now `f9c3e7a1b620`; migration remains source-only and is not applied to either database.
- No consent-capture endpoint, verified destination resolver, delivery worker or provider send has been activated. Main DB remains untouched.

## Notification delivery continuation — 2026-12-11

- Added encrypted verified WhatsApp contact storage, five-minute OTP challenges, keyed OTP digests, five-attempt lockout, challenge rate limit, active-user-only resolver, contact revocation repository operation and audit events.
- Added fenced PostgreSQL outbox worker with SKIP LOCKED, idempotent enqueue contract, lease-generation fencing, bounded attempts, queued-only cancellation and transactional audit of state transitions.
- Expired leases and ambiguous provider outcomes move to outcome_unknown; they are never automatically resent.
- Added allowlisted server-rendered Meta template renderer and standalone scheduler composition. Worker remains disabled by default and is not imported by FastAPI startup.
- Added five worker unit tests, six contact verification unit tests, and four opt-in PostgreSQL tests. PostgreSQL acceptance passed: 4 passed.
- New Alembic head: fa1d8c4e2b70.
- Applied pending migrations from a91d7e4c2b60 through fa1d8c4e2b70 only on sk_gov360_test; database name and revision were re-read and verified. Main sk_gov360 was not accessed.
- Full backend regression before the final contact repository audit/rate-limit hardening: 813 passed, 7 skipped, 2 expected fixture warnings. Final full regression is pending.
- No real OTP, WhatsApp message, provider request or deployment occurred. NOTIFICATION_DELIVERY_ENABLED=false; credentials and template allowlist are not configured.
- No Git staging, commit, push, reset, cleanup or deletion.

## Final notification delivery verification — 2026-12-11

- Added append-only consent recording with effective-time validation and transactional audit; future-effective consent changes do not apply early.
- Tightened WhatsApp transport outcomes: HTTP 429 is the only current provider-confirmed retryable condition; HTTP 5xx, timeout, network loss and malformed success response are outcome_unknown.
- Final focused notification/WhatsApp unit suite: 42 passed.
- Final isolated PostgreSQL acceptance: 5 passed (concurrent claim, lease expiry/fencing, atomic audit transition, encrypted OTP destination verification, and consent effective-time/revocation).
- Final full backend unit/integration regression: 820 passed, 7 skipped, 2 expected duplicate-ZIP-fixture warnings.
- OpenAPI import: 75 paths. Alembic source head and isolated test DB revision: fa1d8c4e2b70.
- The isolated test DB is at fa1d8c4e2b70. Main database sk_gov360 was not accessed.
- Remaining work before usable office workflows: authorized consent/contact API and UI, independently verified OTP sender integration, Meta credentials/approved templates, and manual outcome_unknown reconciliation.
- Notification worker remains disabled. No live OTP or WhatsApp message sent. No secrets inspected. No Git staging, commit, push, reset or cleanup.

## Meta WhatsApp provider adapter — 2026-12-11

- Added MetaWhatsAppOtpSender for Meta-approved Utility OTP templates; added fail-closed factory and OTP template settings.
- Existing Meta notification adapter and OTP sender share Graph API configuration and sanitized error handling.
- OTP sender tests validate payload, E.164/OTP inputs, provider ID and ambiguous timeout behavior.
- Focused provider/contact/worker tests: 29 passed.
- Final backend unit + integration regression: 824 passed, 7 skipped, 2 warnings.
- OpenAPI import: 75 paths.
- Runtime configuration presence check: delivery disabled; Meta phone ID, access token, Graph API version and OTP template are not configured. Secret values were not printed or inspected.
- No live Meta API request or recipient message sent. Authorized contact/consent API/UI and outcome_unknown reconciliation still pending. Main DB untouched.

## WhatsApp self-service UI/API integration — 2026-12-11

- Added authenticated self-service routes for current-user notification status, explicit WhatsApp consent/withdrawal, OTP challenge creation/verification, and verified-contact revocation. Recipient and actor IDs are server-bound to the signed-in user; no arbitrary user ID accepted.
- OTP creation uses the existing Meta WhatsApp OTP template sender and fails closed with HTTP 503 when encryption keys, Meta sender credentials, Graph API version or OTP template are missing.
- Added the WhatsApp Preferences screen at /notification-preferences, navigation entry, API client, and Marathi/Hindi/English translations. It shows consent, contact verification, and delivery worker state; verified phone numbers are never displayed.
- Backend notification preference route tests: 3 passed. Full backend unit/integration: 827 passed, 7 skipped, 2 expected fixture warnings.
- Frontend full suite: 19 files / 48 tests passed; TypeScript/Vite production build passed; ESLint passed.
- OpenAPI: 80 paths, including five /api/v1/notifications/me routes.
- No migration needed. Main database untouched. No real OTP/message sent. Delivery worker remains disabled.
- Remaining operational setup: supply two independent contact encryption keys, Meta WhatsApp sender credentials and an approved authentication OTP template. Run live provider acceptance only after configuration; delivery worker activation remains a separate approval gate.


## Consolidated architecture + API/PostgreSQL acceptance update — 2026-12-11 late

- Created `CONSOLIDATED_ARCHITECTURE_AND_DEPENDENCY_MAP_2026-12-11.md` with the verified 49-table/8-schema inventory, domain ownership, dependency DAG, shared contracts, 80-path API catalogue, migration order and module-by-module DB acceptance gaps.
- Updated `DATABASE_DEPENDENCY_MAP.md` and `MODULE_INTEGRATION_MATRIX.md` with authoritative current facts, explicitly marking older notes as historical.
- Read-only Alembic verification: one source head `fa1d8c4e2b70`; isolated `sk_gov360_test` current revision is `fa1d8c4e2b70`. `alembic check` reports “No new upgrade operations detected.” No migration was applied.
- Added `tests/postgres/test_cross_module_api_database_acceptance.py`: real API-to-PostgreSQL workflows for Department/Office, Grievance (test-only encryption key and sensitive-read denial), Office Tasks and follow-ups, Development Works and milestones, Issue Monitoring observations/review/transition, News source/item, Social Content independent approval, Analytics and append-only Notification Consent. It checks canonical records, audit minimization and cross-domain reference links. No live provider, RSS fetch, OTP or outbound message is used.
- Final combined backend unit + integration + PostgreSQL regression with both RSS and notification PostgreSQL opt-in suites enabled: **860 passed, 7 skipped, 2 warnings**, exit code 0.
- Standalone PostgreSQL suite with opt-in queue tests enabled: **33 passed**, exit code 0.
- Frontend verification: **19 files / 48 tests passed**; ESLint passed; TypeScript/Vite production build passed.
- `git diff --check` passed; only existing LF/CRLF informational warnings. Git HEAD remains `6eb2143`; no staged changes, commit or push.
- Main database `sk_gov360` was not connected to or modified. No new migrations, worker activation, scheduler, live RSS fetch, external AI call, WhatsApp/OTP send, social publication or deployment occurred.
- Remaining: dedicated negative-scope and least-privilege PostgreSQL suites for all domains, document-link/permission cross checks, full authenticated browser E2E, operational policy approvals and production release gates. Persistent scope assignment enforcement remains disabled.


## Department Office privilege correction and latest verification — 2026-12-11

- Read-only PostgreSQL privilege inspection found that the original Department Directory migration granted `SELECT, INSERT` but omitted `UPDATE` on `coordination.department_offices`, although the existing office PATCH workflow updates permitted metadata and activation state.
- Added migration `fb7a1c9d3e20` (parent `fa1d8c4e2b70`) to grant only `UPDATE` to `sk_gov360_app`; downgrade revokes only that privilege. No table/column/data change.
- Applied the migration only to `sk_gov360_test` after verifying its database name and prior revision. Read-back confirms `fb7a1c9d3e20` (head). The application role has SELECT/INSERT/UPDATE and still has no DELETE on Department Offices.
- Added `tests/postgres/test_department_office_update_privileges.py` to verify the exact privilege set, create a department/constituency/office, PATCH office metadata and active state through the API, and confirm the audit before/after metadata.
- Full PostgreSQL acceptance suite with the News and Notification opt-in tests enabled: **33 passed**. Full backend unit + integration regression: **827 passed, 7 skipped, 2 expected duplicate-ZIP-fixture warnings**.
- Alembic `check` against `sk_gov360_test`: **No new upgrade operations detected**. OpenAPI: 80 paths. ORM metadata: 49 tables across eight schemas.
- `SCOPE_ASSIGNMENTS_ENABLED=false`, RSS worker disabled, Notification worker disabled, and AI disabled by default. No live provider calls or production operations.
- Main database `sk_gov360` was not connected to or modified. Git HEAD remains `6eb2143`; no staging, commit, push, reset, cleanup or deletion.


## Grievance PostgreSQL acceptance continuation — 2026-12-11

- Added `tests/postgres/test_grievance_column_privileges.py` using a test-only in-memory generated encryption key; no production key was read or changed.
- The test verifies Grievance's intentionally column-limited UPDATE policy: workflow columns are updateable, the table has no blanket UPDATE grant, and encrypted citizen contact/content columns cannot be updated by the application role.
- It creates a test constituency and encrypted grievance through the API, confirms the response does not expose citizen name/mobile/narrative, and successfully transitions `submitted -> triaged` while changing priority through the API.
- Focused Grievance PostgreSQL acceptance: **1 passed**. Full PostgreSQL suite with News/Notification opt-in tests: **34 passed**. Backend unit + integration remains **827 passed, 7 skipped, 2 warnings** from the latest full regression.
- No schema or privilege migration was needed for Grievance; its column-level grants were correct. Main database untouched; no live citizen data used.


## Office Tasks PostgreSQL integration acceptance — 2026-12-11

- Added `tests/postgres/test_office_task_integrations.py` to exercise task creation, status/priority update, status history, timezone-aware manual follow-up creation/completion, Office Task–Grievance reference linking/unlinking, and audit records through the real API and isolated PostgreSQL application role.
- The test confirms the grievance link response contains identifiers and audit metadata only; no citizen contact or grievance narrative is copied into Office Tasks.
- Focused Office Tasks PostgreSQL acceptance: **1 passed**. Full PostgreSQL acceptance suite with News/Notification opt-in tests: **35 passed**.
- Main database untouched; no worker, provider or external communication activated.


## Development Works PostgreSQL integration acceptance — 2026-12-11

- Added `tests/postgres/test_development_work_integrations.py` for work registration, canonical district/state projection, status/progress updates and histories, milestone creation and completion, Office Task link/unlink, completion requirements, and audit events.
- The test runs through the real API and `sk_gov360_app` role against `sk_gov360_test`; it confirms foreign-key-backed records and histories persist correctly.
- Focused Development Works PostgreSQL test: **1 passed**. Full PostgreSQL suite: **36 passed** with News/Notification opt-in tests enabled.
- Development Work Document links, non-admin scope denial, and finance/legal/inspection policy workflows remain unverified or gated. Main DB untouched.


## Issue Monitoring and Social Content PostgreSQL acceptance — 2026-12-11

- Added `tests/postgres/test_issue_monitoring_integrations.py`: creates an internal issue, adds a manual observation, verifies one-time human review, exercises version-fenced transitions through triage/under-review/confirmed, rejects stale updates and disabled confidential classification/external evidence, links a same-constituency Office Task, and verifies history/audit.
- Added `tests/postgres/test_social_content_integrations.py`: creates and revises immutable content versions, submits for review, rejects author self-approval, approves the exact current version as a separate reviewer, verifies immutable approved state and audit/version/approval rows.
- Focused Issue Monitoring and Social Content PostgreSQL tests: **1 passed each**. Full PostgreSQL acceptance suite: **38 passed** with News/Notification opt-in tests enabled.
- External News/Document evidence links remain disabled pending source permission revalidation; Social Content external publishing remains absent. Main DB and live providers untouched.


## Scope enforcement route acceptance — 2026-12-11

- Added `tests/postgres/test_scope_assignment_route_enforcement.py` using a test-only resolver injected through FastAPI app state and a temporary in-process feature-flag override. It proves exact constituency grants allow access, a different constituency denies access, and a district-level grant does not implicitly authorize a constituency record.
- The test restores the original app state and user dependency after execution. `SCOPE_ASSIGNMENTS_ENABLED` remains false in application configuration; no persistent assignment activation or production change occurred.
- Full PostgreSQL acceptance suite: **39 passed** with News/Notification opt-in tests enabled.


## Analytics PostgreSQL privacy acceptance — 2026-12-11

- Added `tests/postgres/test_analytics_overview_privacy.py` to create Grievance, Office Task, Development Work and Issue records in the isolated test database and verify the read-only analytics aggregates for a specific constituency.
- The test asserts status counts and scope metadata while proving citizen name/mobile, grievance subject/narrative and encrypted-field names are absent from the analytics response.
- Focused Analytics PostgreSQL test: **1 passed**. Full PostgreSQL acceptance suite: **40 passed** with News/Notification opt-in tests enabled.


## Notification consent ordering correction and final regression — 2026-12-11

- The combined cross-module PostgreSQL acceptance exposed a real tie-breaking defect: two consent changes with identical `effective_at` and transaction-stable `created_at` could be ordered by random UUID, allowing an older `allowed` entry to outrank a later `revoked` entry.
- Added migration `fc9d2e6b4a10` (parent `fb7a1c9d3e20`) with a database-generated identity `recorded_order` and updated the latest-consent index. Repository ordering is now effective time first, then deterministic append order. The ledger remains append-only; application role still has SELECT/INSERT only.
- Applied migration only to `sk_gov360_test`; read-back confirms `fc9d2e6b4a10` head. Added a PostgreSQL regression test for equal effective timestamps. The existing cross-module consent revoke workflow now passes.
- Latest PostgreSQL acceptance suite with News/Notification opt-in tests: **41 passed**.
- Combined `tests/unit tests/integration tests/postgres` regression: **868 passed, 7 skipped, 2 expected duplicate-ZIP-fixture warnings**.
- Alembic `check`: no new upgrade operations. OpenAPI: 80 paths. ORM metadata: 49 tables. `SCOPE_ASSIGNMENTS_ENABLED=false`, RSS Worker disabled, Notification Worker disabled. No live provider calls.
- Main `sk_gov360` database untouched. Git HEAD remains `6eb2143`; no staging, commit, push, reset, cleanup or deletion.


## SK-360 single-pass audit and Development Works document-scope acceptance — 2026-12-11

- Consolidated status audit is recorded in `documentation/SK360_SINGLE_PASS_EXECUTION_RUNBOOK_2026-12-11.md`.
- Verified the three requested migration IDs and their dependency order: `d2f70c431a85 -> f6b24a8d913e -> d89a3f174c22`. They are ancestors of the single current head `fc9d2e6b4a10`; isolated `sk_gov360_test` is already at that head. `alembic check` reports no new upgrade operations.
- Added `tests/postgres/test_development_work_document_scope.py`. The test proves an exact constituency-scoped non-Super-Admin can link/list/unlink an allowed document and cannot link a document belonging to a different constituency. The resolver and feature flag are test-local and restored. Focused test: **1 passed**.
- Latest full backend unit + integration + PostgreSQL regression: **869 passed, 7 skipped, 2 expected duplicate-ZIP-fixture warnings**.
- Frontend verification: **19 files / 48 tests passed**; ESLint passed; TypeScript/Vite production build passed.
- OpenAPI: 80 paths; ORM metadata: 49 tables; `git diff --check` passed (only informational LF/CRLF warnings); Git HEAD `6eb2143`, no staged changes.
- Confirmed existing React 19, EN/MR/HI language selector and light/dark theme. 46 Marathi and 11 Hindi dictionary strings contain placeholder corruption and fall back to English; full translation quality is not yet complete.
- AI provider abstraction and Situation Analysis are integrated; AI remains disabled by default. Full document RAG retrieval is not implemented, and `AI_SOURCE_ALLOWED_CLASSIFICATIONS` is intentionally empty. Do not send source documents to external AI until data classification/provider policy is approved.
- Browser E2E remains open: Playwright/Selenium packages and browser runner configuration are absent. Existing root runtime scripts are database-backed document processing checks, not browser E2E.
- Main DB `sk_gov360` untouched. Scope assignments, RSS and Notification workers remain disabled; no live provider call, message, external publication or deployment. No Git staging/commit/push/reset/cleanup/deletion.


## Marathi/Hindi translation repair — 2026-12-12

- Replaced all question-mark corruption placeholders in frontend/src/i18n/mr.ts and frontend/src/i18n/hi.ts with reviewed Marathi/Hindi labels across News Monitoring, AI Situation Analysis, Issue Monitoring, Social Content Approval, Analytics and navigation.
- Updated the i18n regression test to assert actual Marathi and Hindi Social Content labels, while retaining the dictionary-wide no-corrupt-placeholder assertion.
- Placeholder scan across both dictionaries: **0 remaining matches**.
- Frontend regression: **19 test files / 48 tests passed**. ESLint passed. TypeScript + Vite production build passed (1,664 modules transformed).
- No backend, database, migration, runtime flag, worker, provider or Git operation was performed. Main DB remains untouched; Git stage/commit/push/reset/cleanup were not performed.
- Note: this closes the known placeholder-corruption issue, not a full native-language editorial review of every English technical term or all translations.
