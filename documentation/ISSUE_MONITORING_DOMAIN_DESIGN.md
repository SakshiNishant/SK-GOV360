# SK-GOV360 Issue Monitoring — Domain Design

**Status: Source-only architecture proposal — PENDING APPROVAL.** This document defines the domain boundary downstream of News Monitoring. It does not add ORM models, APIs, permissions, migrations, schedulers, or AI workflows.

## Implementation status (2026-12-11)

Implemented source components: `issue_records`, `issue_observations`, `issue_evidence_links`, `issue_status_history`; permission codes `issues.view`, `issues.manage`, `issues.review`; routes for list/create/detail/update, observations, one-time human observation review, transitions, and history; Marathi/Hindi/English issue screen. New records default to internal classification. Non-manual source observations and external evidence links fail closed until source authorization is implemented. Confirmation requires reviewed supporting evidence and an explicit counter-evidence review. The migration is source-only and has not been applied.

Remaining release gates: apply migration only after explicit approval; validate app-role grants and scoped access in isolated PostgreSQL tests; implement permission revalidation for source links before enabling them; approve retention and classification; design issue-to-task link policy; add authenticated browser E2E and accessibility review.

## 1. Purpose and non-goals

Issue Monitoring turns source-backed observations into trackable public/governance issues for the Nandgaon Assembly Constituency. It supports discovery, triage, evidence review, geographic assignment, status tracking, office follow-up, and aggregate situation reporting.

It is not a replacement for News Monitoring, Grievance, Office Tasks, Development Works, or Document Intelligence. It must not treat a news headline, social post, AI summary, or allegation as a verified fact merely because it has been ingested.

## 2. Domain ownership and dependencies

- Issue Monitoring owns issue records, issue observations, evidence links, review decisions, issue status history, and issue-to-task links.
- News Monitoring owns source registry, captured NewsItems, fetch provenance, and source-observation provenance.
- Document Intelligence owns uploaded files, versions, extraction, chunks, storage, and document access controls.
- Constituency owns constituency/area hierarchy.
- Department Directory owns departments/offices.
- Office Tasks owns assignment, due dates, task execution, and task status history.
- Shared Audit owns audit events; Identity/RBAC owns users, roles, permissions and access policy.
- AI provider abstraction is used only for advisory classification/summarization after source permissions and data classification pass.

Dependency direction: Issue Monitoring references NewsItem, Document, Constituency/Area, Department/Office, User, and Office Task identifiers. It does not copy or become the owner of those records.

## 3. Core data model proposal

### issue_records

Proposed fields:
- id UUID primary key.
- title bounded text (required); description optional, with content classification.
- issue_type controlled taxonomy; taxonomy is governed and versioned.
- status: new, triage, under_review, confirmed, action_required, monitoring, resolved, dismissed, merged.
- priority: low, normal, high, critical; priority is an operational assessment, not a truth score.
- constituency_id required; area_id optional and constrained to that constituency.
- owner_department_id / owner_office_id optional references to existing active directory records.
- created_by_id, updated_by_id, timestamps, and optimistic version.
- classification: proposed public, internal, confidential, restricted; default internal until policy is approved.
- resolution_summary optional, with separate permission and audit policy.

### issue_observations

An observation is a source-specific assertion or signal; multiple observations may support, contradict, or contextualize one issue.

Fields:
- id, issue_id, observed_at, recorded_at, recorded_by_id.
- observation_kind: reported_claim, official_statement, field_observation, media_report, administrative_update, counter_evidence, other.
- claim_text bounded and classified; neutral_summary optional.
- assessment: unreviewed, corroborates, contradicts, context_only, unsubstantiated, withdrawn.
- reviewed_by_id, reviewed_at, and reason code.
- A source observation must not be rewritten in place to make a disputed claim appear confirmed; corrections create a superseding observation with an audit trail.

### issue_evidence_links

A link associates an issue or observation with an authoritative existing record:
- id, issue_id, optional observation_id.
- Exactly one evidence target per row: news_item_id or document_id or another explicitly approved source type. Use a typed target table/foreign keys, not an unconstrained arbitrary URL.
- relationship: supports, contradicts, context, official_record, duplicate.
- added_by_id, added_at, optional reviewed_by_id, reviewed_at.
- Snapshot only safe provenance metadata needed for historical explanation; canonical content remains owned by News Monitoring or Document Intelligence.
- Permission checks must re-resolve access to the linked source at read time. An issue link never grants access to a restricted document or NewsItem.

### issue_status_history

Append-only transition record:
- id, issue_id, from_status, to_status, changed_by_id, changed_at, reason code, bounded safe note, request ID.
- No direct mutation/deletion through normal APIs; corrections use a compensating transition and audit event.

### issue_task_links

References existing Office Task IDs; no duplicate task title, assignee, due date, or status. Access to the linked task is checked independently. Link/unlink actions are audited.

## 4. Fact, allegation, inference, and confidence policy

Keep these dimensions separate:
1. Source reliability — metadata about the publisher/source, not proof of an individual claim.
2. Observation assessment — whether a reviewed observation corroborates, contradicts, contextualizes, or remains unsubstantiated.
3. Issue confidence — a human-reviewed aggregate assessment with documented rationale and evidence references.
4. Operational priority — urgency of follow-up, independent of whether a claim is verified.

Do not calculate a numeric confidence score until an approved rubric, calibration method, reviewer workflow, and audit policy exist. Never let an LLM set confirmed, resolved, or public-facing truth status. AI-generated summaries must be labeled as AI-assisted, linked to their source observations, and reviewed before being used in official communication.

## 5. Workflow and transition gates

1. New — created from a human-reviewed candidate or explicit office intake; record initial evidence or reason for monitoring.
2. Triage — check duplicate, geography, classification, sensitivity, source access, and whether this belongs in Grievance or another module.
3. Under review — gather corroborating and contradictory observations; preserve both.
4. Confirmed — requires a designated reviewer, documented rationale, and sufficient reviewed evidence under an approved policy. Confirmation is not a political endorsement.
5. Action required — create/link an Office Task with an authorized owner and due date; task lifecycle remains independent.
6. Monitoring — track ongoing developments without implying that a claim is confirmed.
7. Resolved — requires a resolution basis and reviewer; linked tasks do not automatically resolve the issue.
8. Dismissed — requires reason code and reviewer; preserve evidence and history.
9. Merged — retain a canonical issue ID and a durable merge relationship; do not delete source histories.

Every transition is server-authorized, scope-checked, optimistic-concurrency protected, and audited. Reopen/reversal behavior must be explicit in the transition matrix before implementation.

## 6. API boundary proposal

Versioned endpoints, exact paths pending shared API convention review:
- Create/list/detail issues with bounded filters for status, type, priority, geography, owner, and updated time.
- Add/list observations and append correction/superseding observations.
- Link/unlink evidence and list evidence with source permission checks.
- Review an observation and transition issue status with mandatory reason codes where required.
- Link existing Office Tasks.
- Export only approved, scope-filtered aggregate or redacted records with export audit.

No endpoint should accept a client-supplied confirmed flag, confidence value, actor ID, source reliability score, or arbitrary evidence URL as authoritative input.

## 7. RBAC and row scope

Proposed permissions, subject to RBAC approval:
- issues.view, issues.create, issues.manage, issues.review, issues.confirm, issues.export.
- Sensitive observation text and restricted evidence may require a separate permission such as issues.sensitive.view.
- Apply the shared exact-match constituency/area and department/office scope resolver on every query and mutation; do not infer access from a linked NewsItem, Document, or Task.
- Super Admin behavior follows the existing reserved-role membership policy; sensitive permissions remain explicit grants.
- Field-level redaction is required for confidential/restricted notes, source identities where protected, and citizen-identifying details.

## 8. Audit, privacy, and retention

Audit issue creation, evidence linking/unlinking, observation review, status/priority/owner changes, merge, export, AI assistance, and sensitive reads. Audit metadata contains IDs, action, reason code, request/job ID, and safe bounded metadata only. Do not put claim text, case narrative, document content, credentials, or decrypted citizen details in audit records.

Define retention, legal hold, correction, deletion/anonymization, source withdrawal, and access revocation before accepting real citizen-sensitive material. When a linked source is restricted, deleted, withdrawn, or access-revoked, preserve the link's audit history but do not leak source content; show an access-safe tombstone where policy permits.

## 9. Dashboard and analytics contracts

Dashboard metrics must be derived from issue/status history with a documented metric version and as_of freshness timestamp. Useful measures include open issues by status/area/type, aging buckets, unresolved critical-priority issues, observation coverage, corroborating/contradictory evidence balance, action tasks overdue, and time-to-triage/resolution.

Do not rank villages, communities, people, parties, or public officials by inferred sentiment or unverified allegations. Small-cell suppression and export scope checks are required for potentially identifying aggregates.

## 10. Integration with News Monitoring

- NewsItem remains the canonical captured source record. Issue evidence links reference its stable ID.
- A NewsItem can support multiple issues; an issue can cite many NewsItems and Documents.
- News ingestion must not auto-create confirmed issues. At most, a future reviewed triage queue may suggest candidate issues.
- Preserve original source identity, canonical URL, published/fetched/captured timestamps, language, and provenance from News Monitoring.
- Duplicate canonical URLs should be represented through News Monitoring observation/provenance, not duplicated as new NewsItems or issue evidence.
- If NewsItem scope is broader or narrower than the issue scope, require explicit reviewer justification and enforce the caller's access to both records.

## 11. Integration with Grievance and Office Tasks

A citizen complaint that requires an individual case workflow belongs in Grievance; a broader systemic/public issue may reference a grievance only through an approved privacy-safe aggregate or restricted link. Do not copy grievance narratives, contact fields, or attachments into Issue Monitoring.

Office Tasks own operational follow-up. Issue Monitoring may create/link tasks only through the existing task service/API with normal permissions, scope, assignment history, due-date rules, and audit. Task completion does not automatically confirm or resolve an issue.

## 12. Implementation gates and acceptance criteria

Before implementation:
- Approve issue taxonomy, status transition matrix, confidence rubric, source assessment guidance, data classification, retention, and legal-hold policy.
- Approve exact RBAC permissions, row-scope rules, reviewer roles, and export controls.
- Approve schema ownership, FK design, indexes, uniqueness, migration order, and transaction/audit behavior.
- Confirm News Monitoring database design and persistence adapter are approved and verified in an isolated database.
- Confirm Office Tasks integration contract and Document Intelligence access inheritance.
- Define AI policy and human-review requirements; default AI issue classification/summarization to disabled.

Acceptance:
- An unverified claim cannot be marked confirmed without the required reviewer/rationale/evidence.
- Contradictory evidence remains visible to authorized reviewers and cannot be overwritten by a later corroborating observation.
- Every evidence read rechecks source authorization; linked records do not grant inherited access.
- Every status transition, evidence action, export, and sensitive read is auditable without logging protected content.
- Scope mismatch, stale version, inactive references, unauthorized task links, and duplicate/merge conflicts fail closed.
- Database-free domain tests cover transition matrices, evidence relationships, access decisions, and privacy-safe audit contracts before any DB adapter is built.

## 13. Current status

This design is a planning artifact only. No Issue Monitoring code, model, API, RBAC seed, migration, dashboard, AI automation, or data table has been created by this document. News Monitoring remains the prerequisite implementation stream.