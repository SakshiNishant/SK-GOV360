# Office Task Follow-up Contract

## Scope
A follow-up is a human-scheduled operational reminder associated with an existing Office Task. It is not a citizen-facing communication and does not send notifications.

## Stored fields
- Task ID
- Due timestamp with timezone
- Optional active assignee user ID
- Creator user ID
- Status: open, completed, cancelled
- Completion timestamp and created/updated timestamps

No free-text notes, citizen details, grievance narrative, escalation threshold, recipient hierarchy, or delivery payload is stored.

## Lifecycle
- Create: requires office_tasks.manage and a task that is not closed or cancelled.
- List: requires office_tasks.view and the task's existing geography/organization scope.
- Complete/cancel: only an open follow-up can transition; terminal states cannot be reopened or overwritten.
- Due timestamps must include a timezone.
- The task module records audit events for creation and status changes.
- There is no background scheduler, automatic escalation, or outbound notification.

## API
- GET /api/v1/office-tasks/{task_id}/follow-ups
- POST /api/v1/office-tasks/{task_id}/follow-ups
- PATCH /api/v1/office-tasks/{task_id}/follow-ups/{follow_up_id}

## Database / release gate
- Source migration: f8b2d4e6a910_office_task_follow_ups.py, chained after f7a1c3d9e520.
- Migration remains source-only and has not been applied to any database in this work pass.
- Isolated PostgreSQL acceptance (indexes, grants, row locking, status transitions, rollback, and due-date ordering) must follow explicit approval for additional test DB migrations.
- Main database sk_gov360 remains untouched and must not be migrated without separate explicit approval.

## Escalation boundary
Automatic escalation, SLA thresholds, escalation roles, recipient selection, and notifications remain disabled until approved operational policy and notification-consent/provider contracts exist.
