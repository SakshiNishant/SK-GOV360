# SK-GOV360 Consolidated Architecture & Dependency Map
**Evidence snapshot:** 2026-12-11 | **Repository:** G:\\SK-GOV360 | **Git HEAD observed:** 6eb2143
**Status:** Consolidated engineering baseline; policy and production release approvals remain separate.

## 1. Verified repository topology
- Backend: FastAPI, SQLAlchemy ORM, Alembic, PostgreSQL; API prefix /api/v1.
- Frontend: React 19 + TypeScript + Vite + Tailwind; frontend talks only to backend APIs.
- Shared platform: identity, role/permission checks, request correlation, audit, error handling, database session and document processing.
- AI: provider-neutral ai_engine; AI_ENABLED is disabled by default.
- Background services: RSS ingestion and notification delivery have standalone schedulers; neither is started by FastAPI startup and both are disabled by default.
- Runtime settings observed in source: SCOPE_ASSIGNMENTS_ENABLED=false, NEWS_INGESTION_WORKER_ENABLED=false, NOTIFICATION_DELIVERY_ENABLED=false.
- OpenAPI generated successfully: 80 paths. SQLAlchemy metadata import reports 49 tables across schemas.

## 2. Domain ownership and dependencies
| Layer / owner | Canonical data owned | Depends on | Consumers / integration seam |
|---|---|---|---|
| Identity & RBAC (core) | users, roles, permissions, user_roles, role_permissions, token_revocations, login_rate_limits | none | all APIs, audit actors, assignments, tasks and workflow authors |
| Audit (audit) | audit_logs | core.users | all mutating modules and privileged/sensitive actions |
| Constituency (constituency) | constituencies, areas | core.users for audit/creator metadata | Departments, Grievance, Office Tasks, Development Works, News, Issues, Social Content, scope resolver |
| Department Directory (coordination) | departments, department_offices | constituency/areas | Grievance, Office Tasks, Development Works, Issues |
| Document Intelligence (knowledge) | categories, documents, versions, chunks, tags, processing jobs | core.users, categories | Office Tasks, Development Works, Issue evidence (permission-revalidated link only), AI/RAG |
| Grievance (grievances) | grievances and protected citizen fields | constituency/area, departments, users | reference-only Office Task link; scoped aggregate only |
| Office Tasks (coordination) | tasks, status/assignment history, document links, grievance links, follow-ups | constituency/area, department/office, users, documents, grievances | Development Works task link; Issue task link; notification intent future seam |
| Development Works (development) | works, milestones, status/progress histories, task/document links | constituency/area, department/office, users, Office Tasks, Documents | analytics; reports |
| News Monitoring (research) | sources, items, ingestion jobs, fetch attempts, item observations | users, constituency/area, source registry | AI Situation Analysis; Issue evidence after source permission revalidation; analytics |
| Issue Monitoring (research) | issue records, observations, evidence links, status history, task links | constituency/area, department, users, News Items, Documents, Office Tasks | Office Tasks, analytics, human-reviewed research |
| Social Content (research) | drafts, immutable versions, approvals | constituency, users | human-approved export/publishing adapter (not implemented) |
| Notifications (research) | outbox, consent records, verified contacts, OTP challenges | users; verified consent; Meta template configuration | domain event producers; WhatsApp adapter; no active delivery |
| Analytics | no separate canonical domain records in current vertical | permission-filtered aggregates from owner modules | read-only dashboard/decision support |
| AI Situation Analysis | no persisted analysis records in current endpoint | reviewed News Items, AI permission, News permission, item scope | advisory response only; no task creation/publication/send |

## 3. Dependency direction (acyclic ownership)
```text
core identity/RBAC ───────> all domains
       │                    │
       └──> audit actor <───┘
constituency ──> areas ──> department offices <── departments
       │                         │
       ├──> grievances <─────────┘
       ├──> office tasks <── departments/offices/users
       │       ├──> document links ──> knowledge.documents
       │       ├──> grievance reference links ──> grievances (IDs only)
       │       └──> follow-ups
       ├──> development works ──> office task links + document links
       ├──> news source/item scope ──> RSS ingestion jobs/attempts/observations
       ├──> issue records ──> observations/evidence/history/task links
       └──> social drafts ──> immutable versions ──> approvals

reviewed News Items ──> advisory AI Situation Analysis
owner-module permitted aggregates ──> Analytics
consent + verified contact + approved template ──> notification outbox/worker (disabled)
```
Rules: no module duplicates canonical users, geography, departments/offices, grievances, documents, or tasks. Links carry identifiers and independently re-check both sides' authorization. Domain modules do not write another domain's owned state.

## 4. Shared contracts
- API: versioned /api/v1; FastAPI validates requests, applies backend RBAC/scope checks, invokes domain services and audit. Frontend is not an authorization boundary.
- Identity: Super Admin is role-membership based; is_super_admin boolean is not authoritative. Sensitive Grievance contact/content requires explicit permission.
- Scope: exact geography and organization tuples; no inferred parent/child inheritance. Persistent assignment activation remains disabled. Missing scope or unavailable resolver must fail closed.
- Audit: actor/action/target/request or job correlation and safe metadata; no secrets, decrypted citizen data, case narrative, or document body.
- Documents/RAG: one canonical registry, version, storage and processing path; links never confer document access; unclassified sources remain blocked from AI.
- AI: provider-neutral abstraction, source-linked advisory output, approved classification only, human decision for consequential action.
- Notifications: domain intent -> consent gate -> durable outbox -> verified recipient -> allowlisted provider template -> reconciled outcome. Unknown/denied consent blocks; ambiguous sends are not blindly retried.
- Jobs: durable queue, idempotency, bounded retries, lease-generation fencing, atomic state + audit; worker activation is separate from API deployment.

## 5. Database inventory and migration state
- Current ORM metadata inventory: 49 tables.
- Schemas observed in metadata: core, audit, constituency, coordination, grievances, knowledge, development, research.
- Single Alembic head: fa1d8c4e2b70.
- Read-only Alembic current check against sk_gov360_test returned fa1d8c4e2b70 (head).
- The test DB has therefore reached the current source migration head. This check did not apply migrations.
- Main database sk_gov360 was not connected to or modified.
- Migration order is a single linear chain: identity/audit -> document foundation -> constituency -> department -> grievance -> scope assignments -> office tasks -> development works -> news -> RSS queue -> issue monitoring -> social content -> notification outbox -> issue/task link -> office/grievance link -> office follow-ups -> consent ledger -> delivery/verified contacts.
- Alembic heads reports one head; no branch merge is currently required.
- A database at head is not by itself proof of every table's live privileges, route integration, data lifecycle policy, or production readiness.

## 6. API surface inventory
OpenAPI generated with 80 paths. Registered groups include authentication/me, users, roles, audit, dashboard, access scopes, constituencies/areas, departments/offices, grievances and protected contact/content reads, documents/versions/downloads, office tasks/history/documents/grievance links/follow-ups, development works/milestones/progress/status/task/document links, news sources/items/ingestion enqueue/cancel, issues/observations/reviews/transitions/task links, social content/draft versions/reviews, notification self-service consent/OTP/contact revocation, analytics overview, AI assistant and situation analysis, health checks.
The exact route inventory is generated from app.openapi() during verification; OpenAPI path count alone is not an integration acceptance result.

## 7. Integration acceptance matrix
| Area | Source/API exists | Isolated PostgreSQL evidence | Remaining acceptance |
|---|---|---|---|
| Identity/RBAC/audit | yes | existing role/auth tests | broader role matrix and audit failure/transaction checks |
| Constituency/areas | yes | existing PostgreSQL tests | FK/unique/scope and route parity |
| Department/offices | yes | no dedicated current PostgreSQL suite identified | CRUD, office lifecycle, cross-constituency denial, grants |
| Grievance | yes | no dedicated current PostgreSQL suite identified | encrypted fields, protected reads, FK, audit, assignment/scope |
| Documents/jobs | yes | PostgreSQL document/job/reconciliation suites exist | storage grants, versioning, processing lease and permission inheritance |
| Office Tasks | yes | no dedicated current PostgreSQL suite identified | task lifecycle, history, document/grievance links, follow-ups, exact-scope checks |
| Development Works | yes | no dedicated current PostgreSQL suite identified | FK, milestone/history, task/document links, grants |
| News/RSS | yes | dedicated PostgreSQL queue suite exists | concurrency, duplicate URL, lease fencing, cancel/source-deactivation, provenance and audit |
| Issue Monitoring | yes | no dedicated current PostgreSQL suite identified | issue CRUD, observation review, transitions, evidence authorization, task link |
| Social Content | yes | no dedicated current PostgreSQL suite identified | immutable versions, separation of duties, exact-version approval, grants |
| Notifications | yes | dedicated PostgreSQL delivery queue suite exists | consent ledger, verified contact encryption, outbox atomicity, lease fencing, unknown outcome |
| Analytics/AI | yes | current PostgreSQL-specific route suites not identified | permission-filtered aggregates, source scope, data-classification deny, no sensitive leakage |

## 8. Test and change-control plan
1. Keep existing test DB at fa1d8c4e2b70; do not auto-upgrade or downgrade it.
2. Run full database-free unit/integration regression and all existing PostgreSQL tests with explicit DB_NAME=sk_gov360_test.
3. Add missing PostgreSQL acceptance suites per matrix, each with test-only fixtures, transaction rollback/cleanup, explicit database identity assertion and no live providers.
4. Verify ORM/migration parity, FK/check/index definitions and app-role least-privilege grants for each domain.
5. Add authenticated browser E2E only with a dedicated isolated identity and DB fixture; never provision test identity in main DB.
6. Re-run OpenAPI, frontend tests, TypeScript build, ESLint, migration-head/current checks and diff whitespace checks.
7. Production deployment, new migration activation, worker activation, RSS live fetch, AI provider activation, external publishing and outbound delivery remain separate approval gates.

## 9. Known gates and non-goals
- No policy approval inferred for retention, citizen-data correction/deletion, classification, legal hold, key recovery, emergency Super Admin, issue taxonomy, finance/contractor controls or external publishing.
- SCOPE_ASSIGNMENTS_ENABLED=false; persistent assignment resolver is not active.
- RSS and notification workers remain disabled; no live RSS fetch, OTP, WhatsApp send or social publication.
- AI remains disabled by default; no external AI call.
- No production/main DB migration or deployment.
- No Git staging, commit, push, reset, cleanup or deletion.


## 10. Cross-module API-to-PostgreSQL acceptance added — 2026-12-11
A new isolated-PostgreSQL API acceptance test, `tests/postgres/test_cross_module_api_database_acceptance.py`, now exercises actual FastAPI routes and database persistence for:
- Constituency and area creation; Department and Department Office creation/update.
- Office Task create/update/status history; manual follow-up create/complete.
- Grievance create using a test-only ephemeral AES key, protected contact/content endpoint denial even for role-based Super Admin without explicit sensitive permissions, and reference-only Task–Grievance linking.
- Development Work create/update/progress history/milestone and existing Office Task link.
- Issue create, manual observation, reviewer assessment, rationale-bearing status transition and Office Task link.
- News source and manually captured News Item persistence (no RSS fetch).
- Social draft/version/submit, author self-approval denial and independent reviewer approval.
- Analytics read-only API.
- Notification preference read and append-only consent allow/revoke API persistence. No OTP, Meta request or delivery is invoked.
- Audit rows are queried and checked not to contain the test grievance narrative or contact number.

The test uses only `sk_gov360_test`, a unique test identity, the existing transaction fixture and a test-only encryption key. It does not change schema or production configuration. This closes a substantial route-to-database coverage gap but does not replace dedicated negative-scope, least-privilege, concurrency, retention and browser E2E suites for each module.


## Latest isolated acceptance update — 2026-12-11

- The linear Alembic source head and isolated `sk_gov360_test` revision are now `fb7a1c9d3e20`. This follow-up migration only adds the missing application-role `UPDATE` privilege on `coordination.department_offices`; it adds no table, column, index, or data transformation.
- Department Office update now has an isolated PostgreSQL integration test covering least-privilege grants (SELECT/INSERT/UPDATE; no DELETE), API PATCH behavior and audit metadata.
- Latest full PostgreSQL acceptance: **33 passed** with News and Notification opt-in tests enabled. Latest backend unit + integration regression: **827 passed, 7 skipped, 2 expected fixture warnings**.
- `alembic check` reports no new upgrade operations; OpenAPI remains 80 paths and ORM metadata remains 49 tables across eight schemas.
- `SCOPE_ASSIGNMENTS_ENABLED=false`, both background workers remain disabled, AI remains disabled by default, and the main `sk_gov360` database remains untouched. This test result does not authorize production migration or activation.


## Grievance PostgreSQL acceptance update — 2026-12-11

- Added an isolated API-level PostgreSQL test for encrypted Grievance creation, workflow update and privacy-safe response behavior.
- Verified application-role column grants: workflow fields (`status`, `priority`, `resolution_encrypted`) are updateable while encrypted citizen contact/content fields are not; no blanket table UPDATE is granted. Existing migration grants are correct.
- Full PostgreSQL acceptance is now **34 passed** (News and Notification opt-in tests enabled). No Grievance migration change was required; main DB remains untouched.


## Office Tasks PostgreSQL integration update — 2026-12-11

- Added real PostgreSQL/API acceptance for task create/update, status history, follow-up schedule and completion, reference-only Grievance link/unlink and audit metadata.
- The test verifies no citizen narrative/contact is copied into the task link response. Full PostgreSQL acceptance suite now: **35 passed**.
- Dedicated PostgreSQL coverage for document linking, non-admin exact-scope denial and additional concurrency/rollback cases remains open.


## Development Works PostgreSQL integration update — 2026-12-11

- Added API-level PostgreSQL acceptance for Development Work create/update, canonical constituency district/state projection, status/progress histories, milestone transitions, completion constraints, Office Task link/unlink and audit.
- Full PostgreSQL acceptance suite now: **36 passed**. Document-link permission/scope, non-admin scope denial and finance/legal/inspection policy acceptance remain open.


## Issue Monitoring and Social Content PostgreSQL acceptance — 2026-12-11

- Issue Monitoring now has real PostgreSQL/API acceptance for internal issue creation, manual observation, one-time review, version-fenced transitions, stale-write rejection and same-constituency Office Task link. Confidential classification and external evidence ingestion remain denied.
- Social Content now has real PostgreSQL/API acceptance for immutable versions, author-only revision/submission, reviewer separation, exact-version approval and audit persistence.
- Full PostgreSQL acceptance suite: **38 passed**. External evidence permission revalidation and external publishing remain separate gates.


## Scope enforcement route acceptance — 2026-12-11

- Added PostgreSQL/API route test with a temporary injected scope resolver: exact constituency grant succeeds, mismatched constituency fails, and a district grant does not inherit access to constituency records.
- The test-only feature flag and resolver are restored after execution. Persistent assignment activation remains disabled in the application. Full PostgreSQL suite: **39 passed**.


## Analytics PostgreSQL privacy acceptance — 2026-12-11

- Added API/PostgreSQL acceptance for constituency-scoped aggregates across Grievance, Office Tasks, Development Works and Issue Monitoring.
- Verified counts/status breakdowns and confirmed citizen identity/contact, grievance subject/narrative and encrypted field names do not appear in the response. Full PostgreSQL suite: **40 passed**.


## Notification consent ordering correction — 2026-12-11

- Cross-module PostgreSQL acceptance found that equal effective timestamps and transaction-stable created timestamps could leave the latest consent decision dependent on random UUID order.
- Migration `fc9d2e6b4a10` adds identity-backed `recorded_order`; the consent repository now orders equal-effective-time entries by append order. This preserves the append-only ledger and SELECT/INSERT-only app-role grants.
- Test DB only is at `fc9d2e6b4a10`. Equal-timestamp consent regression and cross-module revoke workflow pass. PostgreSQL suite: **41 passed**; combined backend suite: **868 passed, 7 skipped, 2 expected warnings**.
- Main DB remains untouched; no worker/provider activation.


## Single-pass audit continuation — 2026-12-11

- Development Works document-link path now has PostgreSQL acceptance for non-Super-Admin exact constituency scope, permitted link/list/unlink and cross-constituency denial.
- Full backend regression: **869 passed, 7 skipped, 2 expected warnings**; frontend: **19 files / 48 tests**, ESLint and production build passed.
- Migration chain includes `d2f70c431a85 -> f6b24a8d913e -> d89a3f174c22` and current test DB is at `fc9d2e6b4a10`. Alembic check clean.
- Outstanding: browser E2E runner, full Marathi/Hindi translation cleanup, broad non-admin scope matrix, and approved document RAG/source-data policy. See `SK360_SINGLE_PASS_EXECUTION_RUNBOOK_2026-12-11.md`.
