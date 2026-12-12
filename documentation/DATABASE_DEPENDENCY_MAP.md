# SK-GOV360 Database Dependency Map

**Status: Source map with isolated-test verification.** ORM/migration chain and application-role grants have been verified only in `sk_gov360_test` at Alembic head `a91d7e4c2b60`. This is not a production or main-database schema verification; `sk_gov360` was not connected to or modified.

## 1. Existing ORM inventory

The prior static review identified 19 ORM tables and a corresponding migration path for each. Schema labels below reflect the current model/migration organization as reviewed; deployed schema names and grants must be verified in an approved isolated database.

| Domain/schema | Tables | Owner and dependencies |
|---|---|---|
| Identity/access (`public` per prior review; verify) | `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `token_revocations`, `login_rate_limits` | Platform-owned root records; join tables connect users/roles/permissions; authentication controls reference user/session identity as defined by implementation |
| Core access scope (`core`) | `user_scope_assignments` | Platform-owned explicit, expiring geographic/organizational assignment tuples referencing users and existing Constituency/Department/Office entities; revision `d2f70c431a85` is in the isolated-test migration chain |
| Audit (schema per migration; verify) | `audit_logs` | Platform-owned events; actor references user identity and captures role/request metadata according to implementation |
| Constituency (`constituency`) | `constituencies`, `areas` | Constituency owns geography; area references its constituency |
| Coordination (`coordination`) | `departments`, `department_offices` | Department owns directory; office references department and constituency; optional area is constrained to the same constituency |
| Grievance (`grievances`) | `grievances` | Grievance owns cases; references constituency, optional matching area, optional department, creator and assignee users |
| Office Tasks (`coordination`) | `office_tasks`, `office_task_status_history`, `office_task_assignment_history`, `office_task_documents` | Task records reference existing constituency/area, optional department/office, creator/assignee; append-only histories reference task/users; document links reference `knowledge.documents`; revision `f6b24a8d913e` is included in the isolated-test migration chain |
| Development Works (`development`) | `development_works`, `development_work_status_history`, `development_work_progress_history`, `development_work_milestones`, `development_work_documents`, `development_work_tasks` | Work references existing constituency/area and optional Department/Office; district/state are derived from Constituency; history/milestones reference work and users; document links reference `knowledge.documents`; task links reference `coordination.office_tasks`; revision `d89a3f174c22` is included in the isolated-test migration chain |
| Document/knowledge (`knowledge` per prior review; verify) | `document_categories`, `documents`, `document_versions`, `document_chunks`, `document_tags`, `document_processing_jobs` | Document Intelligence owns records and processing lifecycle; versions/chunks/tags/jobs reference document identities as defined in models/migrations |

## 2. Dependency order and edges

```text
Identity / Access ──────┬───────── Audit actor identity
                        ├───────── Document ownership/processing identity (where modeled)
                        └───────── Grievance creator/assignee identity

Constituencies ──> Areas
       │              ├──> Department Offices <── Departments
       │              └──> Grievances <────────── Departments
       │
       └──> Office Tasks (coordination.office_tasks) ──> status/assignment history
                                                └─────> knowledge.documents (link only)
       └──> Development Works (development.development_works)
                    ├──> status/progress history and milestones
                    ├──> Office Tasks (link only)
                    └──> knowledge.documents (link only)

User Scope Assignments ──> scoped business/API access (resolver activation gated)

Document Categories ──> Documents (JSONB access_scope/classification metadata) ──> Versions
                                ├────> Chunks
                                ├────> Tags
                                └────> Processing Jobs

Audit is a cross-cutting record of actions; it must not become the owner of domain state.
```

Current dependency direction is appropriate: Constituency precedes Department; Department and Constituency precede Grievance. Department does not depend on Grievance. Future projects, tasks, issues, and reports should reference owners rather than duplicate their records.

## 3. Migration evidence and limits

The isolated test database is at Alembic head `a91d7e4c2b60`; its migration chain includes core identity/access, audit evolution, token revocation, login rate limits, document foundation and job lifecycle, constituency foundation/integrity/permissions, Department Directory, Grievance, user-scope assignments, Office Tasks, Development Works, News Monitoring and RSS queue. This verification is limited to `sk_gov360_test`; main/production schema parity remains unverified.

These facts do **not** prove live parity. Pending checks include actual applied revision, deployed schema/table/column state, FK/index/check definitions, ownership, grants, schema usage, application-role dependencies, and data compatibility. The application role’s access to referenced constituency/user tables must be checked with the intended migration grants.

## 4. Ownership and migration rules

- Identity/access and audit are platform-owned; Constituency owns geography; Department owns its directory; Grievance owns case lifecycle; Document Intelligence owns document records and binaries’ lifecycle metadata.
- Domain modules write only their owned records. Use stable foreign keys for integrity within the current shared database; if service boundaries change, define explicit API/event and reconciliation contracts.
- Do not duplicate canonical Department, constituency, user, document or case records.
- Keep migrations dependency ordered and reviewed. Prefer backward-compatible staged changes; document data transformations, privilege changes, rollback/recovery, and index impact.
- Verify migration/model alignment and least-privilege grants in an approved disposable or isolated PostgreSQL environment before production approval.
- No migration should be applied without explicit deployment authorization.

## 5. PENDING APPROVAL / VERIFICATION

- Confirm whether the production model remains one PostgreSQL database with schemas or moves to service-owned databases.
- Confirm exact schema names and all FK edges against migration DDL.
- Verify live schema/grant parity in an authorized isolated environment.
- Verify Office Tasks revision `f6b24a8d913e` ORM/migration parity and grants in isolated test acceptance; do not apply it to main DB without separate approval.
- Verify Development Works revision `d89a3f174c22` ORM/migration parity, indexes, grants and document/task foreign keys in isolated test acceptance; do not apply it to main DB without separate approval.
- Approve migration release, backup, rollback and recovery processes.


## News ingestion - isolated-test database verification

The NewsSource/NewsItem foundation and RSS ingestion job, fetch-attempt, and item-observation ORM/migration records are applied in isolated `sk_gov360_test` only; the main `sk_gov360` database remains untouched. The queue preserves global news_items.canonical_url uniqueness by recording later source sightings as observations rather than overwriting first-capture attribution. The isolated test database is at Alembic head a91d7e4c2b60. No production schema/grant parity is inferred.


## Issue Monitoring — proposed dependencies only

Issue Monitoring is a future domain owner for issue records, observations, evidence links, review decisions, status history, and links to Office Tasks. Proposed foreign-key dependencies are News Monitoring NewsItems, Document Intelligence Documents, Constituency/Areas, Department/Offices, Users, and Office Tasks. These are design references only; no Issue Monitoring ORM table, migration, or deployed schema exists. Evidence links must not grant access to their target records. See ISSUE_MONITORING_DOMAIN_DESIGN.md for the proposed ownership and lifecycle contract.

## Current isolated database verification ? 2026-12-11 (supersedes the earlier no-live-DB statement for the isolated test target only)

The reviewed migration chain through Alembic head `a91d7e4c2b60` has been applied and verified only in the isolated database `sk_gov360_test`. This includes the News ingestion queue and the preceding dependency-ordered module revisions present in that chain. The News queue ORM tables are `research.news_ingestion_jobs`, `research.news_fetch_attempts`, and `research.news_item_observations`; the queue references `research.news_sources`, `research.news_items`, `constituency.constituencies`, `constituency.areas`, and `core.users`.

Least-privilege grants were verified against the application role in `sk_gov360_test`: jobs support SELECT/INSERT/UPDATE; fetch attempts and item observations support SELECT/INSERT but not UPDATE; constituency areas support SELECT but not UPDATE. The News queue PostgreSQL acceptance tests passed 12/12 and the combined backend regression passed 774 tests with 7 skips. These facts do not establish production parity. The main `sk_gov360` database was not connected to or modified. `SCOPE_ASSIGNMENTS_ENABLED` remains false; no production migration or worker activation is authorized by this test result.



## Social Content Studio - source schema pending application

ORM source defines `research.content_drafts`, `research.content_versions`, and `research.content_approvals`. Migration `c4a81d2e7f90` follows Issue Monitoring migration `b72e91a4c630` and is not applied to either test or main DB. Application grants permit draft SELECT/INSERT/UPDATE and version/approval SELECT/INSERT only. Drafts reference canonical constituency and user records. External publishing is not implemented.


## Notification Outbox - source schema pending application

ORM source defines `research.notification_outbox` with unique idempotency key, recipient user reference, channel, template key, locale, related resource reference, requester, correlation ID and queued state. Migration `e2c7b941a605` follows Social Content migration `c4a81d2e7f90`; it is not applied. Application role is SELECT/INSERT only. No delivery state mutation or worker is implemented.


Issue Monitoring also defines `research.issue_task_links` in migration `f5d8c2a91b40`, referencing existing `research.issue_records`, `coordination.office_tasks`, and `core.users`. The migration is source-only and unapplied; the API independently rechecks issue and task scope and requires the same constituency.


## Authoritative consolidated verification — 2026-12-11 (supersedes earlier historical snapshots)

- Current SQLAlchemy metadata import reports 49 tables across core, audit, constituency, coordination, grievances, knowledge, development and research schemas.
- Current single Alembic head: fa1d8c4e2b70. Read-only `alembic current` explicitly targeting `sk_gov360_test` returned fa1d8c4e2b70 (head). No migration was applied during this check.
- The current linear migration chain includes Issue Monitoring, Social Content, notification outbox, Issue–Task links, Office Task–Grievance links, Office Task follow-ups, notification consent and delivery/verified contacts. Earlier sections that describe these migrations as unapplied are historical and superseded by this update.
- Main database `sk_gov360` was not connected to or modified. Test DB status does not establish production parity.
- Exact ORM foreign-key dependency inventory and consolidated domain ownership are recorded in `CONSOLIDATED_ARCHITECTURE_AND_DEPENDENCY_MAP_2026-12-11.md`.


## Latest isolated database and privilege verification — 2026-12-11

- Current source Alembic head and isolated `sk_gov360_test` revision: `fb7a1c9d3e20` (single head). The prior `fa1d8c4e2b70` revision was extended by a narrowly scoped grant-only migration.
- `fb7a1c9d3e20` grants `UPDATE` on `coordination.department_offices` to `sk_gov360_app`, matching the existing office metadata PATCH route. SELECT/INSERT remain; DELETE remains denied. The migration was applied only to `sk_gov360_test`.
- PostgreSQL acceptance suite: **33 passed**. Department Office API update, app-role privilege boundaries and audit metadata are now exercised against PostgreSQL.
- ORM metadata remains 49 tables. `alembic check` reports no new upgrade operations. Main `sk_gov360` was not connected to or modified; production parity remains unverified.


## Grievance least-privilege acceptance — 2026-12-11

- Isolated PostgreSQL test confirms `grievances.grievances` has SELECT/INSERT, no table-wide UPDATE, and only the intended workflow-column UPDATE grants. Citizen contact/content ciphertext columns remain non-updateable to the application role.
- API acceptance confirms encrypted case creation, no citizen PII/narrative in the ordinary response, and a successful allowed status/priority transition. No migration change was required.
- Full PostgreSQL acceptance suite: **34 passed** with News and Notification opt-in tests enabled.


## Office Tasks PostgreSQL integration acceptance — 2026-12-11

- Isolated PostgreSQL/API test now exercises `coordination.office_tasks` create/update, status history, manual follow-up create/complete, `office_task_grievance_links` link/unlink and audit metadata.
- The Grievance association remains reference-only: the response stores/exposes IDs and actor/time metadata, not citizen narrative/contact. Full PostgreSQL acceptance suite: **35 passed**.
- Document-link authorization, non-admin scope denial and additional rollback/concurrency acceptance remain outstanding.


## Development Works PostgreSQL acceptance — 2026-12-11

- Added isolated API/PostgreSQL acceptance for development work persistence, constituency-derived district/state, status/progress histories, milestone lifecycle, task link/unlink and audit records.
- Full PostgreSQL acceptance suite: **36 passed**. Document link permission/scope and non-admin scope cases remain outstanding.


## Issue Monitoring and Social Content PostgreSQL acceptance — 2026-12-11

- Issue Monitoring API/DB test covers issue records, manual observations, review fields, status history/version increments, stale transition conflict, and issue-to-task link persistence with same-constituency enforcement. External evidence remains gated.
- Social Content API/DB test covers drafts, immutable content versions, approvals, author/reviewer separation and exact-version approval. Full PostgreSQL suite: **38 passed**.


## Exact scope route acceptance — 2026-12-11

- Added isolated API/PostgreSQL test for injected scope resolver behavior: exact constituency tuple allows access; wrong constituency and district-only grants deny access to a constituency-scoped issue.
- The resolver and feature flag are test-local and restored; persistent scope assignments remain disabled at runtime. Full PostgreSQL suite: **39 passed**.


## Analytics PostgreSQL privacy acceptance — 2026-12-11

- Added isolated API/PostgreSQL test for scoped aggregate reads across Grievance, Office Tasks, Development Works and Issue Monitoring; verified no citizen PII or grievance narrative leakage.
- Full PostgreSQL acceptance suite: **40 passed**.


## Notification consent deterministic ordering — 2026-12-11

- Migration `fc9d2e6b4a10` adds database identity column `recorded_order` and updates the latest-consent index. The repository uses effective time, then recorded order, so equal timestamps cannot select an older decision by random UUID.
- Isolated PostgreSQL regression confirms later `revoked` wins over earlier `allowed` when `effective_at` is identical. Cross-module revoke workflow passes. Test DB revision: `fc9d2e6b4a10`; PostgreSQL suite: **41 passed**.
- Combined backend regression: **868 passed, 7 skipped, 2 expected warnings**. Main DB untouched.
