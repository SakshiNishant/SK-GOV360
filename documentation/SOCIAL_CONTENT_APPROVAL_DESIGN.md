# Social Content Studio and Approval Workflow

**Status: Initial internal workflow implemented in source; database migration and all external publishing remain gated.**

## Ownership and boundary

The module owns content draft metadata, immutable content versions, and human approval decisions. The frontend supports creation, submission, version history, review, approval/rejection and author revision of draft/rejected content. It does not own social-platform accounts, credentials, delivery, scheduling, or publication. It does not scrape platforms or autonomously publish. News, documents, issues, and grievances remain owned by their respective modules; source links are not currently enabled.

## Lifecycle

1. Draft: an authorized creator creates an internal draft and immutable version 1.
2. In review: only the original author may submit the current draft version.
3. Approved or rejected: a different authorized reviewer records a decision and rationale against the exact current version. Authors cannot approve their own content.
4. Revision: only the author may revise draft/rejected content; revision creates a new immutable version and clears any prior approved-version pointer.
5. Approved version is a record of internal approval only. No publish endpoint or delivery worker exists.

## Data model

- `research.content_drafts`: title, content type, platform, language, constituency, author, lifecycle status, current version, optional approved version.
- `research.content_versions`: immutable body snapshots with unique `(draft_id, version)`; application role has SELECT/INSERT only.
- `research.content_approvals`: immutable reviewer decision, exact version and rationale; application role has SELECT/INSERT only.

## Authorization and audit

`content.view`, `content.create`, and `content.approve` are enforced server-side. All operations require constituency scope. Reviewers must differ from authors. Create, revision, submission, and review actions are audited without copying full draft bodies into audit metadata.

## Migration and release gates

Alembic migration `c4a81d2e7f90` follows Issue Monitoring migration `b72e91a4c630`. It has not been applied to `sk_gov360_test` or `sk_gov360`. Isolated migration, least-privilege verification, PostgreSQL workflow tests, authenticated browser E2E, and accessibility review remain pending. External publishing, platform credentials, delivery retries, scheduling, public disclosure policy and AI drafting integration require separate explicit architecture and policy approval.
