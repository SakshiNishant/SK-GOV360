# SK-GOV360 Final Module Gap Register

**Status: Active working register — PENDING PRODUCTION APPROVAL.** Existing modules are preserved and extended, not recreated. Latest verified regression (2026-12-11): backend unit+integration 795 passed, 7 skipped; frontend 43 passed across 17 files; ESLint and TypeScript/Vite production build passed. Source Alembic head is `f8b2d4e6a910`; isolated `sk_gov360_test` remains applied only through `a91d7e4c2b60`; main DB remains untouched.

Priority: **P0** security/production gate; **P1** prerequisite for dependent modules; **P2** module completion; **P3** later enhancement.

| Priority | Module | Current state | Gap / dependency | Acceptance criteria |
|---|---|---|---|---|
| P0 | Architecture governance | README summary and prior architecture draft exist; consolidated repository documents are being prepared | Approve domain ownership, shared contracts, topology, classification, access scope, retention and deployment gates | Architecture decisions recorded; every module has an owner, inputs, outputs, permissions and acceptance criteria |
| P0 | Secret/key operations | Grievance encryption configuration and controlled missing-key behavior exist | Production secret provisioning, backup/recovery, access, monitoring and offline rotation procedure | Secret is not logged/exposed; recovery and offline re-encryption tested under approved procedure; no unsupported online rotation |
| P0 | Citizen-data governance | Encrypted Grievance fields and sensitive-read permissions exist | Retention, deletion/anonymization, correction, consent, export and breach handling unresolved | Approved policy maps to enforceable lifecycle, access and audit behavior before real citizen data is accepted |
| P0 | Database deployment assurance | Migration chain and app-role grants verified in isolated `sk_gov360_test` at head `a91d7e4c2b60` | Main `sk_gov360` and production parity, backup/rollback and deployment approval remain unverified | Isolated test parity and migration review accepted; production change plan and rollback approved before release |
| P1 | Identity/RBAC/Super Admin | Authentication, users, roles, permissions implemented | Approve reserved-role provisioning, recovery, dual-control/emergency access and least-privilege assignments | No ordinary assignment path; privileged changes audited; scoped access enforced server-side |
| P1 | Audit/security operations | Shared audit model/service/API and chain-related support exist | Live behavior, retention, access, failed-operation event policy and background actor model unverified | Required actions/reads logged without sensitive payloads; integrity verification and retention runbook accepted |
| P1 | Constituency geography | APIs, models and migrations implemented | Operational boundary/import governance and live database parity unverified | Stable scope IDs and integrity rules verified in approved isolated environment |
| P1 | Department Directory (existing) | Models, APIs, RBAC, audit and migration implemented | Office edit/deactivate lifecycle now implemented with scoped PATCH and audit; free-text department type governance and full Browser E2E remain pending | Approved taxonomy and office lifecycle; scoped access and changes audited; no duplicate directory introduced |
| P1 | Grievance (existing) | Encrypted case workflow, API/RBAC/audit and migration implemented | Retention lifecycle, assignment/SLA/history policy, key operations and live DB checks pending | Controlled transitions, separately authorized sensitive reads, approved key/retention controls and isolated DB verification |
| P1 | Notifications/integrations | Provider-neutral event/intent contracts, consent-gated enqueue service, PostgreSQL outbox repository/migration `e2c7b941a605`, and strict WhatsApp Cloud API template adapter implemented | Outbox migration application/DB acceptance; delivery-capable state machine and fenced worker; authoritative consent/opt-out ledger; verified recipient resolver; Meta credentials and approved templates; outcome reconciliation/operations | Durable idempotent intent + audit transaction; minimal metadata only; unknown consent blocks; only approved templates; no blind retry on ambiguous send outcome; delivery disabled by default |
| P1 | Office tasks | Scoped lifecycle, assignment/status histories, due/overdue filters, exact-scope Document links, reference-only Grievance links and manual timezone-aware Follow-up scheduling/status tracking implemented in source; migrations `f7a1c3d9e520` and `f8b2d4e6a910` add link/follow-up tables | New migration application/DB acceptance, internal comments policy, approved escalation thresholds and durable idempotent notifications remain pending | Independent module permissions/scope checks; exact constituency/area/department match; no citizen narrative/contact copying; one-way follow-up state transitions and audit; isolated PostgreSQL verification after migration approval; automatic escalation remains separately gated; notification delivery requires verified consent, configured provider and tested worker |
| P1 | Document Intelligence/RAG | Storage, extraction, versions, chunks, jobs, reconciliation, RBAC and exact-scope route checks exist | Scope migration activation, legacy unscoped record disposition, approved classification/retention, retrieval provenance and restricted indexing | Permission-safe retrieval includes source/version and exact scope; unclassified sources never reach AI; processing is bounded/idempotent; linked modules do not duplicate storage/OCR |
| P2 | Development works/projects | Source implementation: scoped registration, search/filter/pagination, delayed detection, status/progress lifecycle and histories, milestones, existing task links, exact-scope Document Intelligence links and audit; migration d89a3f174c22 verified in the isolated-test migration chain | Main-database migration approval and production parity; explicit legal/financial approval and contractor policy; inspections; grievance linkage; export/report policy | Scoped auditable lifecycle verified after approved migration; approved finance/approval, inspection and external integration policies |
| P2 | News/media monitoring | Source registry/manual capture, hardened RSS/Atom pipeline, PostgreSQL queue/adapter ORM, migration a91d7e4c2b60 applied only in isolated sk_gov360_test, standalone scheduler; 12/12 PostgreSQL acceptance tests passed | Main-database migration approval, retention/rights, operational job/provenance visibility, monitoring and security review before worker activation | Source/time/fetch provenance retained; global URL idempotency and multi-source observations; explicit scope/actor; stale workers cannot write; safe errors; audit/retention verified |
| P2 | Political/public issue monitoring | Initial vertical implemented in source: scoped issue CRUD/list, internal-only classification, manual observations, one-time human observation review, controlled status transitions, append-only status history, audit, RBAC and Marathi/Hindi/English frontend; migration `b72e91a4c630` source prepared but not applied | Isolated PostgreSQL migration/least-privilege verification, authenticated browser E2E, source evidence permission revalidation, isolated verification of the new issue-to-task link, taxonomy governance, approved retention/classification policy and aggregate reporting | Claims remain distinct from verified facts; confirmation requires reviewed supporting evidence, counter-evidence consideration, rationale and reviewer; linked sources never grant access |
| P2 | AI research/situation analysis | Provider abstraction and assistant API exist | Evidence/citation workflow, data-tier policy, module integration and review thresholds | Provider-neutral; source-linked; permitted data only; human review for consequential outputs |
| P2 | Social content approval | Initial internal draft/version/review workflow, API, RBAC, audit and multilingual frontend implemented; migration `c4a81d2e7f90` source prepared but unapplied; no publishing endpoint | Isolated DB migration/permission tests, edit UI, source provenance integration, authenticated browser E2E, policy for external publishing and destination adapters | Author cannot approve own content; immutable exact version approval; no autonomous publication; delivery remains disabled |
| P2 | Analytics/decision support | Basic dashboard endpoint exists | Cross-module metrics, lineage, freshness, access scope, export controls | Versioned metric definitions, scoped results, timestamps/source lineage and audited exports |
| P2 | Frontend | React 19 + TypeScript + Vite + Tailwind CSS v4 application implemented in `frontend/` covering Auth, Dashboard, Constituency, Departments, Grievances (with explicit sensitive-field gates), Office Tasks, Development Works, Documents, AI Assistant, Administration (Users/Roles/Scopes/Audit), Marathi/Hindi/English i18n, Light/Dark themes, and honest planned-module screens; `GET /api/v1/auth/me` added for session identity/permissions | Live PostgreSQL end-to-end browser verification against migrated database and accessibility/security sign-off remain pending | API-conformant workflows, permission-aware sensitive field access, Marathi/Hindi/English support and accessibility acceptance |
| P3 | Advanced intelligence | AI foundation exists | Trend detection, alerting and automated prioritization are not established | Evaluation corpus, measured precision/recall, human control, provenance and bias/error monitoring approved |

## Cross-cutting risks

1. Do not add alternate Department, constituency, user, document, audit, AI-provider, or notification implementations.
2. Do not rely on frontend filtering for authorization or scope.
3. Do not send restricted grievance data to AI or notification providers without approved purpose, minimization and controls.
4. Do not treat migration-source review as live database verification.
5. Do not launch public citizen intake before abuse control, privacy/retention, secure status lookup, attachment scanning, consent and support are designed.

## Approval gates

PENDING APPROVAL: architecture baseline; production key operations; citizen-data lifecycle; Super Admin and permission assignments; geographic access scopes; database deployment/verification; AI data policy; RAG access and retention; notification consent/provider policy; public intake scope.


## News/media monitoring continuation — 2026-12-11

Historical source-only progress snapshot (superseded by the PostgreSQL adapter and isolated verification sections below): source registry/manual capture, hardened RSS/Atom fetch and parser, fetch contracts/provenance, candidate builder, queue-neutral job lifecycle, worker orchestration, and focused database-free tests were present. The migration and adapter have since been applied/verified in isolated `sk_gov360_test` only.


Latest News Monitoring/RSS validation update (2026-12-11): **104 focused tests passed** after candidate-contract hardening for language types, preview item bounds, field types, headline/summary limits, explicit scope/actor IDs, and timezone-aware dates. Python compilation and documentation whitespace checks passed. This is database-free validation only.


## Issue Monitoring design status — 2026-12-11

The source-only domain proposal is documented in ISSUE_MONITORING_DOMAIN_DESIGN.md. Outstanding gates include approval of taxonomy, status transition matrix, confidence/reviewer rubric, data classification/retention, issue-specific RBAC and row scope, evidence-link authorization, task integration, audit policy, and schema/migration design. Implementation is explicitly downstream of the News Monitoring persistence/operational contract. No Issue Monitoring model, API, permission seed, migration, or UI has been created.

Latest News Monitoring/RSS validation update (2026-12-11): **117 focused database-free tests passed** across nine test files after UTF-8-only XML enforcement and 2,048-character canonical URL bounds were added at parser/candidate boundaries. Python compilation and targeted diff whitespace checks passed. This is not PostgreSQL adapter validation; no DB was accessed and no migration was applied.

## PostgreSQL News queue implementation update — 2026-12-11

Historical pre-migration snapshot (superseded below): source implementations included the ORM schema, PostgreSQL SKIP LOCKED durable queue, atomic lease-fenced adapter, fetch attempts and multi-source observations, enqueue/cancel API operations, standalone scheduler, and opt-in PostgreSQL tests. The migration was subsequently applied to isolated `sk_gov360_test` only.


## Current News ingestion verification - 2026-12-11

The News ingestion migration is applied only to isolated sk_gov360_test and is at Alembic head a91d7e4c2b60. The PostgreSQL acceptance suite passed 12/12; combined unit/integration/PostgreSQL regression passed 774 tests with 7 skips. Backend compilation passed. The scheduler remains disabled and its disabled-startup guard was verified. The main database was not connected to or modified. Production migration, retention, operational read permissions, monitoring and controlled deployment remain pending.

## Consolidated implementation and verification update ? 2026-12-11 (supersedes earlier status notes above)

- RSS News Monitoring UI now exposes authorized source selection, constituency/area scope, enqueue/cancel actions, job ID/status and an explicit warning that the worker is disabled. Marathi, Hindi and English RSS labels/status text are supplied. No feed fetch is initiated by the UI itself; enqueue persists a job only.
- Grievance and Office Tasks frontend API clients now have request-contract tests for list/create/update, sensitive Grievance contact/content route separation, task histories, and task-document links. Existing detail pages continue to use their permission-gated endpoints.
- RSS page interaction test exercises queue and cancel controls end-to-end at the React component/API-mock boundary.
- Latest frontend verification: 9 test files, 26 tests passed; ESLint passed; TypeScript/Vite production build passed. Latest combined backend regression: 774 passed, 7 skipped; compileall passed. The opt-in PostgreSQL News queue suite passed 12/12.
- A headless Edge browser smoke test loaded the Vite `/login` route and returned the rendered SK-GOV360 document without a Vite/runtime error. This is not authenticated Browser E2E. Playwright/Selenium packages are not installed, and no dedicated E2E test identity has been provisioned.
- PostgreSQL News queue migration `a91d7e4c2b60` is verified at Alembic head in `sk_gov360_test` only. The main `sk_gov360` database has not been connected to or modified. Worker and persistent scope enforcement remain disabled.
- Retention purge is deliberately not implemented: citizen-case, audit and news-evidence retention durations/rights are policy decisions awaiting approval. Monitoring/alerting has basic `/health` and `/health/database` endpoints only; production-grade worker heartbeat, queue-age alerts, dashboards, notification routing and on-call ownership remain gaps.
- Production database migration, production secrets/key recovery, security sign-off and deployment remain separate change-control gates. No production deployment, live RSS fetch, scheduler start, Git stage/commit/push occurred.
- A retention/monitoring policy proposal is recorded in `RETENTION_MONITORING_POLICY_PROPOSAL.md`; durations, alert thresholds, recipients and legal-hold behavior are deliberately unapproved and inactive.
- Office Tasks API route regression tests now cover timezone-aware overdue cutoffs and datetime audit serialization; a missing `datetime`/`timezone` import in the route module was fixed.
- Department Office edit/deactivate lifecycle is now implemented via `PATCH /api/v1/departments/offices/{office_id}` with constituency+office scope checks, audit event, schema validation, service/repository support and frontend edit/status controls. Seven backend tests and three frontend API tests cover this increment; inactive office listing is permission-gated and allows authorized reactivation.



## Social Content Approval implementation update - 2026-12-11

The initial internal workflow now supports draft creation, immutable versions, author-only submission/revision, reviewer separation-of-duties, rationale-bearing approval/rejection tied to the exact current version, scoped APIs, audit and Marathi/Hindi/English frontend. Migration `c4a81d2e7f90` is source-only and not applied. No platform publishing, scheduling, credentials, or delivery worker is present.


## Notification Outbox implementation update - 2026-12-11

The provider-neutral notification contract now has a PostgreSQL outbox repository that writes the consent-approved intent and its hash-chain audit event in one transaction, with idempotency enforced by a unique key. The table stores only recipient user ID, channel, template key, locale, related resource reference, requester and correlation ID; no message body or contact details. Migration `e2c7b941a605` is source-only and unapplied. No consent provider, delivery adapter, retry worker, or outbound channel is enabled.


## Analytics implementation update - 2026-12-11

`/api/v1/analytics/overview` and the Reports & Analytics screen now provide read-only status aggregates for module datasets the caller is explicitly permitted to view. Constituency, district and state geography grants are resolved without inferred inheritance; record-only and organization-constrained grants do not widen the aggregate. The endpoint never selects grievance contact or narrative fields and returns metric version, snapshot time, source identifiers and latest-record timestamps. Historical trend windows, export and KPI policy remain pending.


## AI Situation Analysis implementation update - 2026-12-11

A new advisory endpoint and AI Assistant screen analyze only explicitly selected, human-reviewed News Items. Both AI and News Monitoring permissions plus per-item constituency scope are required. The response maps `[N#]` references to source records and URLs. The model is instructed to separate reported information from inference and provide neutral administrative options; output is not an official position or verified finding. AI stays disabled by default, and no analysis is persisted or published. See `AI_SITUATION_ANALYSIS_DESIGN.md`.


## Current verified implementation state ? 2026-12-11 evening (authoritative; supersedes historical snapshots above)

### Code and API inventory

- FastAPI OpenAPI generation succeeds and currently exposes 75 paths. Registered vertical routers include Grievances, Office Tasks (including scoped reference-only Grievance links and manual follow-up scheduling), Development Works, News Monitoring, Issue Monitoring, Social Content Approval, Analytics, and AI Situation Analysis.
- Issue Monitoring is present in source as a scoped API/UI workflow: internal-only issue records, manual observations, one-time human observation review, rationale-bearing transitions, status history, and issue-to-existing-office-task links. External evidence links remain intentionally blocked until source-permission revalidation is implemented. The issue taxonomy/classification/retention policy remains an approval gate; the existence of source code does not imply policy approval or production readiness.
- Social Content Approval is present in source as draft creation, immutable version history, author-only revisions/submission, reviewer separation-of-duties, rationale-bearing decisions bound to the current version, scoped APIs, audit and multilingual UI. No external publishing, scheduling, provider credentials or delivery worker exists. The rejected-draft edit flow now preserves its constituency and waits for version history before enabling revision; a focused UI regression test covers this.
- Analytics `/api/v1/analytics/overview` is a read-only scoped aggregate endpoint. It only includes datasets whose view permission is present, excludes citizen contact and grievance narrative fields, and returns metric version, snapshot timestamp, scope and source identifiers. Exports and historical KPI policy remain unimplemented.
- AI Situation Analysis is advisory only and accepts explicitly selected human-reviewed News Items, requires AI and News Monitoring permissions and per-item constituency scope, maps source references to source records, and does not persist, publish, create tasks or send notifications. AI remains disabled by default.
- News RSS ingestion has a hardened fetch/parser pipeline, durable PostgreSQL queue adapter, source/job APIs and a standalone scheduler entry point. The worker remains disabled and no live RSS fetch has been initiated.

### Latest verification

- Backend: `tests/unit` + `tests/integration` — **795 passed, 7 skipped**, 2 expected duplicate-ZIP-fixture warnings; exit code 0. Office Tasks focused service/route suite: **32 passed**, including independent Grievance scope checks, link/unlink authorization, follow-up create/update storage-failure handling (503 + rollback), audit metadata, scheduling and one-way completion/cancellation, closed-task guard, completion timestamp, assignee removal history and timezone-aware date validation.
- Frontend: **17 test files, 43 tests passed**; includes Office Task detail, Grievance-link and Follow-up API coverage; TypeScript/Vite production build passed; ESLint passed.
- OpenAPI import/generation — **75 paths**, including `/api/v1/ai/situation-analysis`, `/api/v1/analytics/overview`, Office Task–Grievance links and Follow-up endpoints.
- Alembic source-code head is `f8b2d4e6a910`. The isolated test database was previously approved/applied only through `a91d7e4c2b60`; later migrations remain unapplied. No migration was run in this continuation.

### Remaining integration and release gates

1. Apply and verify the full migration chain only in the isolated test DB after explicit approval for the additional revisions; then run PostgreSQL acceptance tests for Grievance, Office Tasks, Development Works, Issue Monitoring, Social Content, Notification Outbox and cross-module links.
2. Add authenticated browser E2E with a dedicated isolated test identity; current frontend tests exercise React/API mock boundaries, not a live authenticated database workflow.
3. Complete remaining policy inputs: issue taxonomy/classification/retention, citizen-data retention and correction, grievance encryption key recovery, AI data classification, Social Content source provenance and any external publication policy. Notification delivery process is explicitly authorized; activation still requires verified recipient consent records, Meta credentials, approved templates, delivery-state migration and isolated PostgreSQL acceptance.
4. Add source-record permission revalidation before enabling News/Document evidence links in Issue Monitoring; never let an evidence link grant access.
5. Office Task–Grievance reference linking and manual Follow-up scheduling are implemented in source under `OFFICE_TASK_GRIEVANCE_LINK_CONTRACT.md` and `OFFICE_TASK_FOLLOW_UP_CONTRACT.md`; internal comments and automated escalation thresholds remain blocked pending privacy/audit policy; the notification delivery process is authorized but cannot activate until recipient consent, provider configuration, worker and database acceptance are complete.
6. Production database migration, production secrets, worker activation, live RSS fetch, outbound notifications/social publishing and deployment remain disabled pending technical readiness checks and operational runbooks; notification-process authorization is recorded, but no live send has occurred.

### Safety and repository state

- Main database `sk_gov360` was not accessed or modified. No migration was executed in this continuation.
- RSS worker/scheduler remains disabled; no live fetch, external publication, outbound notification or deployment occurred.
- No Git staging, commit, push, reset or cleanup was performed. Existing modified and untracked files were preserved.
- Earlier sections in this register are historical snapshots and may contain outdated test counts or pre-implementation descriptions; use this current section for the present source state.


## Consolidated architecture and DB integration continuation — 2026-12-11

- Master consolidated architecture/dependency artifact created: `documentation/CONSOLIDATED_ARCHITECTURE_AND_DEPENDENCY_MAP_2026-12-11.md`. It supersedes stale counts and module status snapshots in earlier sections.
- Verified 49 ORM tables, 8 schemas, 80 OpenAPI paths, a single Alembic head `fa1d8c4e2b70`, and isolated test DB current revision at the same head. Alembic metadata check found no drift; no migration was applied.
- Added a cross-module PostgreSQL API acceptance test spanning Department/Office lifecycle, Grievance encryption and sensitive-field denial, Office Task lifecycle/follow-ups, Development Works/milestones, Issue review/transitions, News source/items, Social Content independent approval, Analytics and append-only notification consent.
- Full backend unit + integration + PostgreSQL regression (RSS and notification opt-in DB tests enabled): **860 passed, 7 skipped, 2 warnings**. Dedicated PostgreSQL suite: **33 passed**.
- Frontend: **19 files / 48 tests passed**; ESLint and TypeScript/Vite production build passed.
- Remaining acceptance gaps: dedicated module-by-module negative-scope/least-privilege tests, document link scope tests across all consumers, authenticated browser E2E, policy/operations approval. This is not production sign-off.
- Main DB remains untouched; no migrations applied in this task; all workers and live integrations remain disabled; no Git staging/commit/push.


## Latest acceptance and privilege correction — 2026-12-11

- Department Directory office metadata PATCH required `UPDATE` on `coordination.department_offices`. The original grant was incomplete. Migration `fb7a1c9d3e20` now grants UPDATE only (no DELETE) and is applied only to isolated `sk_gov360_test`.
- New PostgreSQL acceptance test verifies app-role SELECT/INSERT/UPDATE and absence of DELETE, office API creation/update/deactivation, immutable ownership IDs in the response, and audit before/after data.
- Latest PostgreSQL suite: **33 passed**. Latest backend unit + integration suite: **827 passed, 7 skipped, 2 expected fixture warnings**. Alembic check: no schema drift; OpenAPI: 80 paths; ORM metadata: 49 tables.
- Remaining PostgreSQL acceptance gaps for Department/Grievance/Office Tasks/Development Works/Issue Monitoring/Social Content still need dedicated coverage beyond the tests currently present; do not infer full module DB acceptance from the 33-test suite.
- Main database, production deployment, live RSS/notification workers and external provider calls remain untouched/disabled.


## Grievance database acceptance continuation — 2026-12-11

- Added PostgreSQL acceptance for Grievance encrypted create, privacy-minimized response, status/priority update and column-level app-role grants. Workflow columns remain updateable; citizen contact/content ciphertext remains protected; no table-wide UPDATE.
- Full PostgreSQL acceptance suite: **34 passed**. This closes a focused database acceptance gap for Grievance workflow and privilege boundaries; broader Grievance lifecycle, scope, protected-read and retention acceptance remains open.


## Office Tasks PostgreSQL acceptance continuation — 2026-12-11

- Added isolated PostgreSQL/API coverage for task lifecycle, history, manual follow-up state transitions, reference-only Grievance link/unlink and audit metadata. Sensitive grievance content is not copied into link records or responses.
- Full PostgreSQL acceptance suite: **35 passed**. Remaining Office Tasks DB coverage includes document-link scope/permission checks, non-admin exact-scope denial, and more rollback/concurrency cases.


## Development Works PostgreSQL acceptance continuation — 2026-12-11

- Added isolated API/PostgreSQL coverage for work create/update, derived geography, status/progress history, milestone completion, work completion constraints, Office Task link/unlink and audit.
- Full PostgreSQL acceptance suite: **36 passed**. Development Work Document links, non-admin scope denial, finance/legal/contractor and inspection policy workflows remain open.


## Issue Monitoring and Social Content acceptance continuation — 2026-12-11

- Added PostgreSQL acceptance for internal issue lifecycle, observation review, version-fenced status transitions, stale update rejection and same-constituency task links. Confidential classification and external News/Document evidence remain blocked until policy/permission revalidation.
- Added PostgreSQL acceptance for Social Content immutable versions, author-only revision/submission, reviewer separation, exact-version approval and audit.
- Full PostgreSQL acceptance suite: **38 passed**. Remaining gates include non-admin scope denial, source evidence permission revalidation, external publishing policy and broader operational review.


## Scope enforcement route acceptance continuation — 2026-12-11

- Added a real API/PostgreSQL route test for exact constituency scope grants, mismatched constituency denial and no inferred district-to-constituency inheritance using a test-only injected resolver.
- Persistent scope assignment remains disabled by default. Remaining work: expand route coverage across every module, validate persistent grant administration and test app-role privileges before any activation. Full PostgreSQL suite: **39 passed**.


## Analytics PostgreSQL acceptance continuation — 2026-12-11

- Added isolated PostgreSQL/API acceptance for constituency-scoped aggregates across four owner modules and verified that citizen name/contact and grievance narrative do not leak into analytics output.
- Full PostgreSQL acceptance suite: **40 passed**. Historical trends, KPI governance, exports and non-admin scope matrix remain open.


## Consent ledger ordering correction and final verification — 2026-12-11

- Fixed deterministic consent ordering with migration `fc9d2e6b4a10` and identity-backed `recorded_order`. Equal-effective-time revocation now wins by append order; ledger remains append-only and application role cannot update/delete records.
- PostgreSQL regression covers equal timestamps and the full cross-module consent-revoke workflow. PostgreSQL suite: **41 passed**.
- Combined backend unit/integration/PostgreSQL suite: **868 passed, 7 skipped, 2 expected warnings**; Alembic check clean. Main DB untouched, workers disabled.


## SK-360 single-pass audit update — 2026-12-11

- Verified Development Works document links against real PostgreSQL with a non-Super-Admin exact-scope resolver: permitted document link/list/unlink passes; cross-constituency document link is denied. Test: `tests/postgres/test_development_work_document_scope.py`.
- Full backend unit/integration/PostgreSQL regression: **869 passed, 7 skipped, 2 expected fixture warnings**. Frontend: **19 files / 48 tests**, lint and production build passed.
- Requested migration IDs `d2f70c431a85`, `f6b24a8d913e`, `d89a3f174c22` are in the applied linear test-DB history; current test DB head is `fc9d2e6b4a10`. Alembic check clean.
- Remaining gates: broad non-admin endpoint matrix; complete MR/HI translations (46 MR + 11 HI placeholder strings currently fall back to English); browser E2E (Playwright/Selenium absent); document RAG retrieval (not implemented; source AI classification allowlist is empty); policy approvals for AI source data, finance/procurement/inspection, and production release.
- Detailed commands and safeguards: `documentation/SK360_SINGLE_PASS_EXECUTION_RUNBOOK_2026-12-11.md`.


## Translation placeholder remediation — 2026-12-12

The previously recorded 46 Marathi and 11 Hindi question-mark placeholder strings have been replaced in the source dictionaries. A fresh scan of frontend/src/i18n/mr.ts and frontend/src/i18n/hi.ts found **zero** placeholder runs. The i18n test now checks the real Marathi/Hindi Social Content labels as well as dictionary-wide placeholder absence. Frontend suite: **19 files / 48 tests passed**; ESLint and TypeScript/Vite production build passed. Full language editorial review remains separate; this update does not imply complete translation certification.
