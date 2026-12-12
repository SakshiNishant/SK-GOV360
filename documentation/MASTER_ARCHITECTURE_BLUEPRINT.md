# SK-GOV360 Master Architecture Blueprint

**Status: Working baseline — PENDING APPROVAL.** This document consolidates the repository evidence and prior Department Directory, Grievance, and architecture reviews. It is not production approval.

## 1. Purpose and scope

SK-GOV360 supports governance and public service operations for Nandgaon Assembly Constituency, Nashik District, and Maharashtra State. It is intended to provide constituency administration, government coordination, citizen case management, development monitoring, document intelligence, research, reporting, and approved communications in Marathi, Hindi, and English.

## 2. Verified implementation baseline

Existing backend modules and foundations include:

- Authentication, user and role administration, permissions, token revocation, and login-rate controls.
- Shared audit service, audit API, and audit persistence/migration history.
- Constituency and area APIs, ORM models, services, repositories, migrations, and tests.
- Department Directory APIs, models, services, repositories, RBAC, and migration; department offices now support scoped create/list/update/deactivation with audit. This is existing implementation; do not recreate it.
- Grievance APIs, models, services, repositories, RBAC, encrypted citizen fields, audit hooks, migration, and database-free unit/API tests. This is existing implementation; do not recreate it.
- Document Intelligence foundations: document metadata, versions, tags, chunks, processing jobs, storage adapters, extraction, chunking, and reconciliation.
- AI assistant/provider abstraction and provider-related tests.
- A basic dashboard API and CI workflow.

Latest combined backend unit/integration/PostgreSQL regression: **774 passed, 7 skipped, 0 failures**; the seven skips are Windows symlink-creation limitations. Frontend: **26 passed**, ESLint and TypeScript/Vite production build passed. Isolated `sk_gov360_test` is at Alembic head `a91d7e4c2b60`; this does not establish main-database or production parity.

## 3. Target module catalogue

| Module | Baseline status | Ownership boundary |
|---|---|---|
| Identity, authentication, RBAC | Implemented foundation | Users, roles, permissions, sessions/revocation and authorization policy |
| Audit and security operations | Implemented foundation | Audit event persistence, verification and access policy |
| Constituency administration/geography | Implemented | Constituencies and areas |
| Department Directory | Existing implementation | Departments and department offices |
| Citizen Grievances | Existing implementation | Grievance cases, encrypted contact/content/resolution and case lifecycle |
| Document Intelligence | Implemented foundation | Document metadata, versions, chunks, jobs, storage and extraction lifecycle |
| AI research and situation analysis | Partial foundation | Provider-neutral AI workflows, evidence and analysis provenance |
| Office operations and tasks | Implemented in source and frontend; migration chain verified at isolated test DB head | Assignments, due dates, follow-up, status/assignment history and Document links; authenticated Browser E2E and operational policy remain pending |
| Development works/projects | Implemented in source and frontend; migration chain verified at isolated test DB head | Scoped work register, canonical constituency geography, department/office owners, cost metadata, milestones, progress/status histories and Document Intelligence links |
| News/media monitoring | Source registry/manual capture, secure RSS/Atom ingestion, PostgreSQL queue/adapter, isolated-test migration and frontend enqueue/cancel controls; worker disabled | Source registry, secure RSS/Atom ingestion, deduplication, fetch provenance and scoped evidence |
| Political/public issue monitoring | Initial source vertical implemented; DB migration and production activation gated | Scoped issues, observations, human review, status history, evidence references and task-link seam |
| Social content and approval | Initial internal draft/version/review/approval source implemented; migration unapplied; external publication disabled | Draft, immutable versions, author/reviewer separation, exact-version approval and audit |
| Notifications/external integrations | Consent-gated intent service and durable outbox source implemented; migration unapplied; delivery disabled | Durable intent, consent, preferences, adapters, retry and delivery status |
| Analytics/decision support | Basic dashboard only | Governed metrics, lineage, freshness and scoped reporting |
| Responsive frontend | Implemented in `frontend/` (React 19, TypeScript, Vite, Tailwind CSS v4); live end-to-end DB verification pending | User workflows through versioned `/api/v1` APIs |

## 4. Component boundaries

- The frontend communicates through authenticated, versioned APIs; it is never an authorization boundary and never connects directly to PostgreSQL or AI providers.
- FastAPI owns request validation, authorization, domain orchestration, and audit invocation.
- PostgreSQL is the proposed authoritative store for structured records. Schema-per-domain ownership is present in parts of the implementation; exact deployed schema state is **PENDING APPROVAL/VERIFICATION**.
- Each domain owns its writes and lifecycle. Consumers reference stable identifiers and do not create shadow copies of Department, constituency, user, document, or grievance records.
- Document storage and processing use shared adapters and jobs rather than module-specific upload/OCR pipelines.
- AI providers are accessed only through the shared provider abstraction.
- Queue technology, object storage provider, deployment topology, and frontend framework are **PENDING APPROVAL**. README names Redis, S3-compatible storage, and a responsive frontend; this does not confirm their operational deployment.

## 5. Shared contracts

### Authentication, RBAC and Super Admin

- Protected operations require authentication and explicit permission checks; deny by default.
- Permission codes use stable `module.action` names. Existing examples include `departments.view/manage`, `grievances.view/manage/contact.view/content.view`, `documents.view/manage`, and `constituency.view/manage`.
- Sensitive fields have narrower permissions than general record visibility. Geographic/organizational scope is enforced server-side.
- Current Super Admin authorization is based on membership in the reserved `Super Admin` role; the `User.is_super_admin` boolean is not authoritative. Ordinary user administration must not assign the reserved role.
- Provisioning, emergency access, recovery, dual control, and auditing for Super Admin membership are **PENDING APPROVAL**.

### API versioning and errors

- Continue the existing `/api/v1` route convention.
- Define shared error envelopes and status behavior for validation, authentication, authorization, missing records, conflicts, unavailable dependencies, and unexpected errors.
- Never expose stack traces, database/provider details, cryptographic errors, secrets, or submitted sensitive values. Use bounded pagination and request correlation IDs.
- Long-running work uses durable job identifiers/status; retryable writes should be idempotent where duplicate submissions have consequences.
- Exact error envelope and idempotency policy are **PENDING APPROVAL**.

### Audit

- Mutations, privileged changes, sensitive reads, exports, AI actions on restricted data, external delivery, and publication approval emit shared audit events.
- Record actor, action, target, request/job identity, and safe metadata. Exclude credentials, decrypted citizen details, case narrative, and document contents.
- Transaction behavior, failure-event policy, retention, export, access, and chain verification operations are **PENDING APPROVAL/VERIFICATION**.

### Database ownership

- Identity/access and audit are platform-owned; Constituency owns geography; Department owns departments/offices; Grievance owns cases; Document Intelligence owns document lifecycle.
- Use foreign keys for same-database relationships requiring referential integrity. If future services split databases, use explicit API/event ownership and reconciliation rather than informal duplicated state.
- Migrations are reviewed, additive where practical, dependency ordered, tested in an approved isolated environment, and deployed only through an approved change process.
- Migration chain and least-privilege grants were verified only in isolated `sk_gov360_test`; the main `sk_gov360` database was not connected to or modified.

### AI provider abstraction

- Domain modules use the internal provider-neutral AI contract, not provider SDKs directly.
- Requests declare purpose, data classification, language, and provenance needs. Provider adapters normalize timeouts and errors; credentials remain server-side.
- AI output is advisory and source-linked. Human approval is required for consequential decisions and public content.
- Sending grievance contact or unredacted restricted content to an AI provider is prohibited until a purpose-specific policy is approved.

### Document Intelligence and RAG

- Maintain one canonical document registry, binary storage lifecycle, version history, extraction, chunking, and retrieval path.
- RAG retrieval must enforce the source document’s permissions and scope, returning source/version provenance with answers.
- Processing is asynchronous, bounded, idempotent, auditable, and protected by format/content checks. Linked domain records reference document IDs rather than duplicating document content.
- Restricted-content indexing, deletion/re-index behavior, scanning and retention are **PENDING APPROVAL**.

### Notifications and integrations

- Domain modules create durable notification intents; shared adapters deliver WhatsApp/email or other approved channels.
- Consent, opt-out, language/templates, minimum content, rate limits, idempotency, retries, delivery status and audit are required.
- External publication requires explicit human approval. Provider choice and operating policy are **PENDING APPROVAL**.

### Data classification and encryption

Proposed tiers, pending approval: **Public**, **Internal**, **Confidential**, and **Restricted personal/sensitive**. Every module must classify fields and control logs, analytics, AI prompts, exports, and notifications accordingly.

Grievance field encryption exists in source and missing-key operations have controlled failure behavior. Production key provisioning, access, backup/recovery, and an offline rotation procedure are **PENDING APPROVAL**. Replacing the key without re-encryption would make existing encrypted values unreadable. Do not implement online rotation without a separately reviewed safe design.

### Frontend/backend integration

- API schemas are the frontend contract. Backend authorization remains authoritative.
- Support Marathi, Hindi, and English through validation, errors, search and content workflows, not labels alone.
- Sensitive fields are fetched only from separately authorized endpoints and should not be unnecessarily cached client-side.
- Frontend technology, hosting, token-storage approach, accessibility criteria and release process are **PENDING APPROVAL**.

## 6. Architecture risks and controls

- **Incomplete production boundary:** README describes Redis, S3-compatible storage and a responsive frontend; their use/deployment is not established for the reviewed modules. Approve actual target topology before relying on those components.
- **Data lifecycle:** Grievance retention/deletion/anonymization is unresolved. Do not accept real citizen data until policy and operational controls are approved.
- **Key loss/rotation:** no key ID or online rotation exists. Use a reviewed offline migration/recovery procedure.
- **Access scope:** module permissions exist, but jurisdiction/team-level row scoping needs a shared rule.
- **Integration duplication:** prevent parallel OCR/RAG, department registries, AI SDK integrations, notification senders, and audit stores.
- **Circular dependency:** preserve direction Constituency → Department → Grievance. Department must not depend on Grievance; shared platform services must not depend on domain modules.
- **Database assurance:** migration source does not prove deployed schema, grants or constraints. Verify in an approved isolated database before production rollout.

## 7. Approval status

Pending approval: this blueprint, topology, geographic access policy, Super Admin operations, data classification/retention, AI data boundary, document/RAG policy, notification/publication policy, frontend/deployment choices, and production database verification process.

## 8. Phase 1 implementation status

- Shared request-validation error handling now removes submitted `input` and internal `ctx` from validation details for all routes, while preserving the established HTTP 422 `{ "detail": [...] }` response shape. Focused unit tests cover sanitization, response shape, and handler registration; endpoint-level integration could not be verified in this environment.
- Authentication, RBAC/Super Admin membership checks, audit persistence, document-processing job lifecycle, and AI provider abstraction continue to use their existing implementations; this increment did not duplicate them.
- Persistent geographic/organizational assignment model, resolver repository, and access-scope administration APIs exist in source. Exact scope checks are wired to Constituency/Area, Department/Office, Grievance, and Document routes. The migration chain is verified in `sk_gov360_test`; `SCOPE_ASSIGNMENTS_ENABLED` remains false, so persistent assignment enforcement is not active in production.
- Provider-grounded AI uses a deny-by-default source access boundary requiring existing permissions, an approved classification allowlist, and exact scope; no source class is approved yet. Document Intelligence stores access scope and defaults source classification to unclassified. Notification event/intent contracts and an affirmative-consent enqueue service exist, but durable outbox, consent storage, delivery provider, retry/status operations, document classification governance, and frontend integration remain incomplete.

## 9. Access-control continuation

- Super Admin retains the existing role-membership administrative bypass, but the existing grievance contact/content permissions now require an explicit permission grant even for Super Admin. The RBAC seeder no longer automatically assigns those two permissions; existing database assignments were not changed or inspected.
- A database-independent exact-match scope contract now covers constituency/district/state, department/office, record assignments, and data classifications. It fails closed for missing scope and unmapped restricted political analysis/system-credential classifications.
- Persistent user-scope assignments and their resolver/API now exist in source. Their Alembic revision `d2f70c431a85` is unapplied. Scope checks are wired into existing business routes but remain inactive for persistent grants while `SCOPE_ASSIGNMENTS_ENABLED=false`.


## News ingestion architecture continuation — 2026-12-11

The News Monitoring source registry/manual capture foundation, secure RSS/Atom pipeline, PostgreSQL queue/provenance adapter, enqueue/cancel APIs and frontend controls are implemented. Migration is verified only in `sk_gov360_test`; the worker remains disabled. Retention, operational read permissions, monitoring and production deployment remain pending. The detailed source-only proposal is `NEWS_INGESTION_DATABASE_DESIGN.md`; it proposes explicit job scope/actor snapshots and atomic lease-fenced persistence. Queue technology, source-deactivation behavior, actor policy, retention, and permissions remain pending. No production migration, scheduler start, or live worker activation is claimed by this update.


## Issue Monitoring design continuation — 2026-12-11

The initial Issue Monitoring vertical is implemented in source: scoped issue CRUD, manual observations, one-time reviewer assessment, reasoned status transitions, audit, RBAC and Marathi/Hindi/English UI. Migration `b72e91a4c630` follows `a91d7e4c2b60` but remains unapplied. The module owns issue/observation/review/history records; canonical News, Document, Constituency, Department, Office Task, User and Audit records remain owned by their existing modules. Confirmation requires reviewed supporting evidence and explicit counter-evidence consideration. External source linking remains disabled until permission revalidation is implemented. See ISSUE_MONITORING_DOMAIN_DESIGN.md.


## PostgreSQL News queue implementation update — 2026-12-11

News Monitoring now has ORM records, a PostgreSQL-native durable queue using SKIP LOCKED, a lease-fenced SQLAlchemy adapter, a standalone scheduler, and opt-in PostgreSQL acceptance tests. Alembic revision a91d7e4c2b60 is applied and verified only in isolated sk_gov360_test; the main sk_gov360 database remains untouched. The scheduler is outside FastAPI startup and remains disabled by default. PostgreSQL acceptance tests passed 12/12 and combined unit/integration/PostgreSQL regression passed 774 tests with 7 skips. Retention, operational job/provenance read permissions, security review and production deployment remain approval gates.


## Current News ingestion verification - 2026-12-11

The News ingestion migration is applied only to isolated sk_gov360_test and is at Alembic head a91d7e4c2b60. The PostgreSQL acceptance suite passed 12/12; combined unit/integration/PostgreSQL regression passed 774 tests with 7 skips. Backend compilation passed. The scheduler remains disabled and its disabled-startup guard was verified. The main database was not connected to or modified. Production migration, retention, operational read permissions, monitoring and controlled deployment remain pending.

## Consolidated verification update ? 2026-12-11 (supersedes earlier News queue migration status)

News Monitoring now includes the RSS/Atom secure fetch pipeline, durable PostgreSQL queue and atomic lease-fenced persistence, enqueue/cancel APIs, standalone disabled-by-default scheduler, and frontend enqueue/cancel controls. Migration `a91d7e4c2b60` is applied only in isolated `sk_gov360_test`; the main `sk_gov360` database remains untouched. The queue acceptance tests passed 12/12; the latest combined backend regression passed 774 tests with 7 skips. Frontend verification passed 23 tests, lint and production build. The login route rendered in headless Edge; authenticated Browser E2E remains pending.

Retention policy and purge, operational queue/provenance read permissions, worker heartbeat/queue-age monitoring and alert routing remain unimplemented or pending approval. Do not infer production readiness from isolated DB tests. `NEWS_INGESTION_WORKER_ENABLED=false` and `SCOPE_ASSIGNMENTS_ENABLED=false` remain the safe defaults. Other planned domains ? social content approval, notifications/outbox delivery, advanced political intelligence workflows and governed analytics ? still require their own implementation and tests. Production migration and deployment require explicit change control.



## Social Content Studio implementation update - 2026-12-11

The internal content workflow now has scoped draft, immutable version, approval/rejection, separation-of-duties and audit APIs plus multilingual UI. Migration `c4a81d2e7f90` is source-only. There is intentionally no external publication or scheduling path. See `SOCIAL_CONTENT_APPROVAL_DESIGN.md`.


## Notification Outbox implementation update - 2026-12-11

A PostgreSQL repository now persists affirmative-consent notification intent metadata and the corresponding audit event in one transaction, with unique idempotency. It stores no message body or recipient contact data. Migration `e2c7b941a605` remains unapplied. No consent provider, delivery worker, retry scheduler or external channel is enabled.


## Analytics overview implementation update - 2026-12-11

Reports & Analytics now aggregates only the modules a caller is authorized to view, filtered by explicit constituency/district/state grants. It exposes status counts, latest record timestamps, source identifiers and a metric version; it does not expose grievance narratives, citizen contacts, or raw exports. Trend windows, KPI governance and export controls remain future work.


## AI Situation Analysis implementation update - 2026-12-11

The AI Assistant now includes a source-grounded situation analysis workflow for 1-8 reviewed News Items, with independent news permission and constituency scope checks. It returns `[N#]` source mappings, is advisory only, and never consumes Grievance/citizen data or triggers operational actions. AI remains disabled by default. See `AI_SITUATION_ANALYSIS_DESIGN.md`.
