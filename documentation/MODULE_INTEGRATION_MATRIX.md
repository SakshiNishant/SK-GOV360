# SK-GOV360 Module Integration Matrix

**Status: Working contract draft — PENDING APPROVAL.** Department Directory and Grievance are existing modules. This matrix defines integration direction and controls; it does not authorize implementation or database operations.

| Producer/owner | Consumer | Contract | Required controls | Status |
|---|---|---|---|---|
| Identity/RBAC | All modules and frontend | Authenticated actor, role membership, permission decision | Deny by default; backend enforcement; least privilege; geographic scope; audit privilege changes | Foundation exists; operational policy pending |
| Constituency | Department Directory | Constituency and area IDs | Referential integrity; area belongs to selected constituency; scoped access and audit | Implemented dependency; live DB unverified |
| Constituency + Department | Grievance | Geography and department IDs; active reference validation | Same-constituency area constraint; assignment scope; sensitive reads separated | Implemented basic relationship; jurisdiction policy pending |
| Shared audit | All domain modules, workers and integrations | Actor, action, target, request/job ID, safe before/after metadata | Exclude secrets, citizen narrative and decrypted contact; define transaction/failure/retention behavior | Shared implementation exists; live guarantees pending verification |
| Document Intelligence | Grievance, projects, tasks, research, news | Document ID/version, processing state, permission-checked retrieval and provenance | Access inheritance; scanning; retention/deletion consistency; no duplicated upload/OCR | Foundation exists; domain links/contracts pending |
| AI abstraction | Research, issue analysis, document Q&A, social drafting | Purpose-tagged request and response with language, permitted data, provenance and model metadata | Classification gate; provider isolation; redaction; timeouts; human review; no direct SDK use by domains | Provider foundation exists; use policy pending |
| Grievance | Tasks, notifications, analytics | Case ID, status/assignment events, due/escalation intent, safe aggregate | Minimize PII; permission/scope checks; no sensitive details in notification preview; audit | Not established as integrated workflows |
| Office Tasks | Departments, offices, Constituency/Area, users, Document Intelligence, Audit, Notifications | Exact existing owner IDs, task lifecycle/status and ownership history, scoped document ID links, safe due/assignment intents | RBAC plus exact scope; no inherited geography/org; audit metadata excludes task descriptions; documents retain their own access checks; notifications remain durable-intent only | Initial task lifecycle and document links implemented; notification delivery remains pending |
| Development Works | Constituency/Area, Departments/Offices, Office Tasks, Document Intelligence, Audit | Canonical constituency location (district/state derived from Constituency), existing department/office IDs, work lifecycle and milestone references, linked task/document IDs | Existing development.view/manage plus exact geography/organization; district/state grant matches only the exact canonical district/state; finance values are not copied to audit; linked tasks and documents retain independent authorization | Source vertical implemented; migration and database grants pending isolated verification; approval/contractor/inspection workflows not implemented |
| Department Directory | Grievance, projects, tasks | Canonical department/office IDs and active state | Single source of truth; clear deactivation and reassignment behavior | Basic reference exists; lifecycle incomplete |
| News/media ingestion | Issue monitoring, research, analytics | Source item, URL/source identity, time, language, fetch provenance and source observations | SSRF-resistant fetch; UTF-8 XML parser; global URL idempotency; explicit actor/geography; lease fencing; access/retention | Source registry/manual capture, PostgreSQL durable jobs/adapter, source-only migration, standalone scheduler and opt-in PostgreSQL concurrency tests exist; migration unapplied and worker disabled |
| Issue monitoring | Research, analytics, social drafting, Office Tasks (future link) | Issue ID, geography, observations, human review, evidence references and state | Separate verified fact from inference; source permission is independent; internal-only until policy approved | Initial scoped CRUD/observations/review/transitions/history and UI implemented; scoped reference-only Office Task link API added; migrations source-only, external evidence gated |
| AI drafting | Social approval | Draft text, source references, language, model metadata and version | AI output remains advisory; human approval required; approved version immutable; audit | News-only situation analysis is source-linked and advisory; provider remains disabled; social content approval workflow exists but no AI drafting integration |
| Approval workflow | External publishing adapter | Approved exact version, destination, schedule and approver | No autonomous publication; credentials server-side; delivery audit and outcome | Internal draft/version/review/approval workflow implemented; external publishing adapter deliberately absent |
| Grievance/tasks/reports | Notification adapter | Durable delivery intent, recipient preference/consent, template and locale | Idempotency, bounded retry, opt-out, minimal content, delivery status/audit | Consent-gated intent service and transactional PostgreSQL outbox source implemented; consent source and delivery adapter remain disabled |
| All modules | Analytics/dashboard | Scoped aggregates, metric definition/version, source freshness | Scope enforcement, lineage, export auditing, re-identification review | Basic dashboard exists; cross-module metrics pending |
| Frontend | All APIs | `/api/v1` schemas, auth (`/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`), pagination, errors and request correlation | Backend remains authorization authority; Marathi/Hindi/English UI; Light/Dark theme; restricted grievance data fetched only on explicit action when authorized | Frontend implemented in `frontend/` and verified with mocked API unit/component tests, lint, and production build; live DB-backed E2E pending |

## Shared integration requirements

### API and error contract

Use `/api/v1`; standardize validation/auth/permission/not-found/conflict/unavailable/internal errors, correlation IDs and bounded pagination. Responses must not leak request PII, secrets, cryptographic internals, provider details or database internals. Exact envelope and retry/idempotency conventions are **PENDING APPROVAL**.

### RBAC and Super Admin

Use stable `module.action` permissions, deny by default, enforce scope in backend queries, and use separate permissions for sensitive fields. Current Super Admin authorization is role-membership based; no new boolean or module bypass is allowed. Membership provisioning and emergency controls are **PENDING APPROVAL**.

### Audit

Audit mutations, privileged changes, sensitive reads, exports, AI use on protected data, external delivery and publication approval. Never include credentials, decrypted citizen fields, case narratives, or document contents. Live transaction, retention, access and chain verification remain **PENDING VERIFICATION**.

### AI, RAG and data protection

AI calls use the provider abstraction and declare purpose/data class. RAG respects the source document’s permissions and returns provenance. Grievance contact/content must not enter AI prompts, analytics exports, or outbound messages without approved need, minimization and controls. Key custody and offline rotation for Grievance encryption are **PENDING APPROVAL**.

### Notifications and external systems

Modules emit durable intents; adapters own delivery, retries, idempotency, opt-out, localization and delivery state. External publication always requires human approval. Provider, consent model and template/content policy are **PENDING APPROVAL**.

## Dependency-first implementation order

1. Approve architecture, data classification, geographic access, role policy, retention, AI/RAG and integration contracts.
2. Complete shared API/audit/secret/queue/storage operational contracts; verify existing foundations only in an explicitly approved isolated environment.
3. Close current Department lifecycle and Grievance policy/key/retention gaps without recreating either module.
4. Implement shared notification and office task foundations.
5. Implement development works/projects using existing constituency, Department, document and task owners.
6. Implement news/media source ingestion and provenance, then complete isolated DB/security verification for the initial Issue Monitoring vertical.
7. Extend AI research and analytics over governed sources; add human-approved social content workflow.
8. Treat public citizen intake and broader external integrations as separately reviewed exposure expansions.

All policy, infrastructure, provider, and production database decisions not evidenced by the repository are **PENDING APPROVAL**.

## Phase 1 implementation update

Shared FastAPI request-validation errors now omit submitted values and validation context globally while retaining the existing 422 response envelope. Focused unit tests cover sanitization, response shape, and handler registration. Endpoint-level integration could not be verified in this environment. Existing authentication/RBAC, audit, AI provider, and document job components remain the canonical implementations.

Durable cross-domain event delivery, notifications, and frontend integration remain pending. Geographic/organizational assignments and exact-scope route checks are wired in source for Constituency/Area, Department/Office, Grievance, and Document APIs. `SCOPE_ASSIGNMENTS_ENABLED` remains false; the migration is unapplied, so persistent assignments have not been activated or DB-verified. New documents store exact access scope in the existing JSON metadata column; older unscoped documents are denied to ordinary users. New uploads default to `unclassified`, and document-grounded AI is denied until an approved source-classification allowlist exists.

### Access-control continuation

The centralized permission dependency preserves Super Admin's ordinary administrative bypass but requires explicit existing RolePermission grants for `grievances.contact.view` and `grievances.content.view`. The seed policy excludes those codes from automatic Super Admin assignment and does not alter existing database assignments. Persistent explicit scope assignments, a repository resolver, and assignment administration endpoints feed the pure exact-match evaluator. Existing business routes use the resolver through dependency injection and fail closed; activation remains gated on the unapplied migration. Ordinary Super Admin scope bypass remains based on role membership, while record assignment narrowing and sensitive Grievance permissions remain enforced. Restricted Political Analysis has no implemented permission mapping and is denied by the contract.

### Shared contracts continuation

Provider-grounded AI has a deny-by-default source access gate requiring both existing AI/source permission decisions, an approved classification allowlist, and exact scope; no source class is currently approved. Notification intents and domain events have provider-neutral, content-minimizing contracts; an intent service requires affirmative consent and an atomic intent/audit repository adapter. Durable outbox, consent storage, delivery providers, and retries remain unimplemented pending policy and persistence decisions. The existing audit writer validates a common privacy-safe event contract before database work and propagates failures to callers. Document scope metadata and route checks reuse the existing JSONB field and scope evaluator; HTTP and database-backed verification remain pending.


## News ingestion integration continuation — 2026-12-11

The News/media ingestion row remains planned pending approval, but its source-only foundation now includes hardened RSS/Atom fetch/parse, URL/provenance contracts, candidate mapping, queue-neutral lease lifecycle, and worker orchestration. `NEWS_INGESTION_DATABASE_DESIGN.md` defines the proposed integration seam for source identity, explicit actor and constituency/area scope, idempotent item capture, fetch attempts, and item observations. Issue Monitoring remains downstream and must consume source-linked evidence; it must not bypass News provenance or treat inferred claims as verified facts. No durable job queue, DB adapter, scheduler, Issue Monitoring module, or social-platform scraper is activated.


## Issue Monitoring integration contract — 2026-12-11

Issue Monitoring source now owns issue/observation/evidence-link/review/status-history records and has scoped APIs, RBAC and a multilingual UI. It consumes canonical geography and department references. NewsItem/Document evidence linking and Office Task linking remain disabled until source permission revalidation and link policy are implemented. Evidence links do not grant inherited access; Grievance content is never copied. Migration `b72e91a4c630` is source-only and unapplied. Full gates: ISSUE_MONITORING_DOMAIN_DESIGN.md.

### News ingestion activation gate

The source-only RSS pipeline is not a production ingestion service. Before it can be activated, approve queue/scheduler technology, source-deactivation behavior, actor and scope snapshot rules, language override policy, retention/rights, and operational RBAC. Then implement the proposed job/fetch-attempt/observation schema and a single-transaction, lease-fenced persistence adapter. Acceptance must include concurrent claims, lease-generation fencing, duplicate URL races, source deactivation during fetch, geography/actor revalidation, cancellation races, and full rollback. The detailed test matrix is in NEWS_INGESTION_DATABASE_DESIGN.md. No migration or DB operation is implied.

## PostgreSQL News queue implementation update — 2026-12-11

The News/media integration row now has ORM schema, PostgreSQL SKIP LOCKED queue, atomic lease-fenced persistence, fetch provenance and cross-source observations, enqueue/cancel APIs, and a standalone scheduler. Source deactivation cancels queued work and blocks in-flight completion; language and actor/geography are snapshotted at enqueue. Migration a91d7e4c2b60 is applied only in isolated sk_gov360_test; the main database remains untouched. PostgreSQL acceptance tests passed 12/12; combined regression passed 774 tests with 7 skips. The scheduler remains disabled. Retention, operational job/provenance visibility permissions, security review and production deployment remain pending.


## Current News ingestion verification - 2026-12-11

The News ingestion migration is applied only to isolated sk_gov360_test and is at Alembic head a91d7e4c2b60. The PostgreSQL acceptance suite passed 12/12; combined unit/integration/PostgreSQL regression passed 774 tests with 7 skips. Backend compilation passed. The scheduler remains disabled and its disabled-startup guard was verified. The main database was not connected to or modified. Production migration, retention, operational read permissions, monitoring and controlled deployment remain pending.

## Consolidated frontend and RSS integration update ? 2026-12-11

RSS News Monitoring enqueue/cancel controls are now present on the News Monitoring page for users with `news_monitoring.manage`, with source, constituency and optional area context. The UI shows queued/cancelled status and explicitly explains that the worker is disabled. It does not poll for live job progress because operational job/provenance read endpoints and their permission policy are not yet approved. Grievance and Office Tasks UI API clients have focused contract tests covering their core create/list/update, history and protected-data/document-link endpoints. Frontend verification: 26/26 tests, ESLint and production build passed. Headless Edge successfully rendered the login page; authenticated Browser E2E remains pending.

## Department Office lifecycle continuation ? 2026-12-11

Department offices now support scoped, audited updates and deactivation through `PATCH /api/v1/departments/offices/{office_id}`. The operation re-resolves the office's constituency and office-level grant before mutation; department/constituency/area ownership references are immutable through this endpoint. Backend unit tests cover schema normalization, missing records, successful audited commit, and cross-constituency denial. Frontend API client and edit/status controls are wired. No database migration is needed because the existing `coordination.department_offices` schema already has `is_active` and the editable metadata fields. Listing inactive offices requires Super Admin membership or `departments.manage`; this allows authorized reactivation without exposing inactive records to ordinary viewers.



## Social content approval integration update - 2026-12-11

Social Content owns versioned internal drafts and reviewer decisions only. API operations require constituency scope and content RBAC; authors cannot approve their own versions. Approved version IDs are recorded exactly, and versions/approval records are insert-only for the application role. No external platform credentials, publish endpoint, scheduling, or delivery worker exists. Migration `c4a81d2e7f90` remains unapplied. See `SOCIAL_CONTENT_APPROVAL_DESIGN.md`.


## Notification outbox integration update - 2026-12-11

Consent is checked before enqueue; UNKNOWN and DENIED never enqueue. The PostgreSQL adapter persists only delivery metadata and the audit event in one transaction with unique idempotency. Outbox migration `e2c7b941a605` is source-only. No provider, worker, or external send path is enabled pending consent, opt-out, delivery and operational policy.


## AI Situation Analysis integration update - 2026-12-11

AI situation analysis consumes only reviewed News Items after `ai.assistant.use`, `news_monitoring.view`, and per-item constituency scope checks. It returns source references and an advisory analysis; it does not persist, create tasks, or publish content. AI provider remains disabled by default.


## Authoritative consolidated integration state — 2026-12-11 (supersedes historical snapshots above)

- OpenAPI currently generates 80 paths. Registered domains include identity/RBAC, audit, constituency, departments, grievances, documents, office tasks, development works, news/RSS, issue monitoring, social content, notification preferences, analytics and AI situation analysis.
- Current ORM metadata contains 49 tables. Current Alembic source head and isolated `sk_gov360_test` revision are both `fa1d8c4e2b70`; the read-only revision check applied no migration.
- Office Task–Grievance reference links and manual follow-ups are implemented in source and their migrations are included in the isolated test DB chain. Issue–Task links, Issue Monitoring, Social Content and notification consent/delivery schemas are likewise in the current chain.
- RSS queue and notification delivery have dedicated PostgreSQL acceptance suites. Other domain workflows still need dedicated DB-backed acceptance coverage, especially Department, Grievance, Office Tasks, Development Works, Issue Monitoring and Social Content.
- Persistent scope assignment remains disabled by `SCOPE_ASSIGNMENTS_ENABLED=false`. RSS and notification workers remain disabled. AI provider remains disabled. No live external calls or production deployment are implied.
- The complete ownership, DAG, table/API inventory and per-module acceptance gaps are maintained in `CONSOLIDATED_ARCHITECTURE_AND_DEPENDENCY_MAP_2026-12-11.md`.


## Latest source and isolated PostgreSQL acceptance update — 2026-12-11

- Department Directory office PATCH has an isolated PostgreSQL acceptance test after migration `fb7a1c9d3e20` granted the application role UPDATE on `coordination.department_offices` without DELETE. The test verifies API mutation and audit metadata.
- Office Task–Grievance reference links and manual follow-ups are present in source and in the isolated migration chain; they still require dedicated PostgreSQL route/lifecycle/privilege acceptance beyond the current suite.
- Development Works, Grievance, Issue Monitoring and Social Content have source/API implementations; their remaining PostgreSQL acceptance requirements in the consolidated architecture matrix remain open.
- Latest full PostgreSQL acceptance: **33 passed**. Latest backend unit + integration regression: **827 passed, 7 skipped, 2 expected fixture warnings**. Main database remains untouched; workers, AI provider and external publishing/delivery remain disabled.


## Grievance PostgreSQL acceptance continuation — 2026-12-11

- Grievance now has an isolated API-level PostgreSQL acceptance test for encrypted creation, workflow update and column-level least-privilege grants. Sensitive ciphertext columns remain non-updateable to the app role and are not returned in ordinary API responses.
- Full PostgreSQL acceptance suite: **34 passed**. Broader Grievance scope/assignment, protected-read and retention policy acceptance remains open.


## Office Tasks PostgreSQL acceptance continuation — 2026-12-11

- Task create/update, status history, manual follow-up create/complete, reference-only Grievance link/unlink and audit metadata now have a real isolated PostgreSQL/API acceptance test.
- The link contract remains identifiers-only; no grievance contact/narrative is copied. Full PostgreSQL acceptance suite: **35 passed**. Document-link scope and non-admin scope denial remain to be tested.


## Development Works PostgreSQL acceptance continuation — 2026-12-11

- Development Works now has API/PostgreSQL acceptance for registration, lifecycle/history, milestones, completion and Office Task linking. Full PostgreSQL suite: **36 passed**.
- Document links and non-admin exact-scope denial remain to be tested; finance/legal/inspection workflows remain policy gated.


## Issue Monitoring and Social Content PostgreSQL acceptance — 2026-12-11

- Issue Monitoring has DB-backed API coverage for issue/observation/review/history, version fencing and same-constituency Office Task linking; external evidence remains permission-gated.
- Social Content has DB-backed API coverage for immutable versions, reviewer separation and exact-version approval. Full PostgreSQL suite: **38 passed**. External publishing remains unimplemented.


## Scope enforcement route acceptance — 2026-12-11

- Added PostgreSQL/API test proving exact constituency grant enforcement and deny-by-default behavior for mismatched and parent-level-only grants. Test resolver/flag are temporary; runtime `SCOPE_ASSIGNMENTS_ENABLED=false` remains unchanged.
- Full PostgreSQL acceptance suite: **39 passed**. Full cross-module non-admin scope matrix remains open.


## Analytics PostgreSQL privacy acceptance — 2026-12-11

- Analytics now has DB-backed API acceptance for scoped Grievance, Office Task, Development Work and Issue status aggregates with citizen PII/narrative leakage assertions. Full PostgreSQL suite: **40 passed**.
- Historical KPI policy, exports and broader non-admin scope tests remain open.


## Notification consent ordering integration correction — 2026-12-11

- Fixed consent tie-breaking using migration `fc9d2e6b4a10` and identity-backed append order; equal-effective-time revocation now reliably supersedes the earlier entry.
- The cross-module API/DB revoke workflow passes. PostgreSQL suite: **41 passed**; combined backend regression: **868 passed, 7 skipped, 2 expected warnings**.
