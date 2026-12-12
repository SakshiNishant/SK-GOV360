# Office Task–Grievance Link Contract

## Purpose
Associate an operational Office Task with an existing Grievance without duplicating grievance content, citizen contact information, or resolution data.

## Data boundary
- The link stores only task ID, grievance ID, actor ID, and creation timestamp.
- The Office Task API does not return encrypted grievance contact/content/resolution fields.
- A link is not an access grant. Every list, create, and unlink operation independently checks the caller's Office Task scope and Grievance case classification permission.
- A link can be created only when constituency, area, and department identifiers match exactly.
- The UI displays only the grievance reference code, status, and link timestamp. The user must open the Grievance module, which performs its own authorization checks, to see case details.
- If access to a linked grievance is revoked, the link-list endpoint omits that link from the caller's response.
- The association is metadata and can be unlinked; unlinking never changes the grievance state.

## API
- GET /api/v1/office-tasks/{task_id}/grievances
- POST /api/v1/office-tasks/{task_id}/grievances/{grievance_id}
- DELETE /api/v1/office-tasks/{task_id}/grievances/{grievance_id}

Required permissions:
- List: office_tasks.view + grievances.view
- Link/unlink: office_tasks.manage + grievances.view

All mutations and links are audited. Audit metadata contains only the grievance ID, not citizen content.

## Database / release gate
- Source migration: f7a1c3d9e520_office_task_grievance_links.py, chained after f5d8c2a91b40.
- Migration is source-only and has NOT been applied to either database in this work pass.
- Apply only to the isolated test database after explicit approval for the additional migration revisions, then verify least-privilege grants, FK behavior, duplicate handling, rollback, and concurrent link attempts.
- Main database sk_gov360 remains out of scope and must not be migrated without separate explicit approval.

## Follow-up and escalation boundary
- Existing due date, overdue filtering, assignment history, and status history provide basic follow-up tracking.
- No automatic escalation thresholds, recipient hierarchy, notification delivery, or escalation SLA are introduced without approved operational policy.
- Internal free-text comments remain disabled until classification, retention, correction, and audit policy are approved.
