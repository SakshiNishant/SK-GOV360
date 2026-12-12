# SK-GOV360 — Retention, Monitoring & Alerting Policy Proposal

**Status: Draft for governance approval — NOT ACTIVE.** No purge, archive, anonymization, worker activation, or production alert delivery is enabled by this proposal.

## 1. Purpose

Define the decisions and controls required before retention automation and operational alerting can be implemented safely across citizen cases, audit records, news evidence, documents, tasks, and background jobs.

## 2. Retention decision register

| Data class | Owner | Required decision | Safe interim behavior |
|---|---|---|---|
| Grievance identity/contact/narrative | Grievance | Statutory/business retention, closure trigger, legal hold, correction, deletion/anonymization and citizen rights | Retain under current access controls; do not purge or export automatically |
| Audit events | Audit | Minimum legal retention, tamper-evidence, legal hold, archival and access policy | Append-only; no automated deletion |
| News items and source observations | News Monitoring | Publisher rights, source terms, evidence value, retention from capture/last observation, takedown handling | Retain; no automatic content purge |
| RSS jobs and fetch attempts | News Monitoring | Operational retention, debugging needs, provenance retention and archive rules | Retain; no cleanup job |
| Documents, versions and extracted chunks | Document Intelligence | Record schedule by category, legal hold, binary and derived-text lifecycle | Preserve existing version/provenance behavior; no automatic purge |
| Office tasks and histories | Office Operations | Operational record schedule, closure/archive rules and audit dependencies | Retain histories; no automatic purge |
| Authentication/security events | Identity/Security | Security log retention and incident hold | Preserve existing security controls; no automated purge |

No retention duration is proposed as a default. Each row requires a policy owner, applicable statute/order, trigger, duration, legal-hold behavior, disposal method, audit evidence, and approval date.

## 3. Disposal safety requirements

- A retention process must be dry-run first and report counts/record identifiers without exposing sensitive payloads.
- Legal holds and unresolved investigations override ordinary expiry.
- Audit records must not be silently deleted or rewritten. Any archive/compaction design must preserve verifiability and chain continuity.
- Deleting a parent must not orphan fetch provenance, case history, document versions, or foreign-key references.
- Grievance deletion/anonymization must account for encrypted fields, backups, exports, search indexes, AI/RAG chunks, and notification copies.
- Purge execution must use a dedicated least-privilege role, bounded batches, idempotent checkpoints, transaction limits, before/after counts, and an immutable audit event.
- Restore tests must demonstrate that retention operations do not break referential integrity or audit verification.

## 4. Monitoring and alerting requirements

### Current baseline

- `/health` returns application process status.
- `/health/database` executes `SELECT 1` and reports database connectivity.
- RSS scheduler is standalone and disabled by default; no production worker heartbeat, queue-age monitor, operational job/provenance read API, alert delivery, or on-call integration is currently established.

### Required signals

| Signal | Proposed condition | Threshold / owner |
|---|---|---|
| API liveness/readiness | Process alive; database reachable; migration compatibility confirmed | PENDING APPROVAL |
| RSS queue age | Oldest queued job exceeds the approved processing SLO | PENDING APPROVAL |
| RSS worker heartbeat | No heartbeat within the configured lease/heartbeat tolerance while worker is expected to run | PENDING APPROVAL |
| RSS failure/retry rate | Consecutive or percentage failure threshold exceeded | PENDING APPROVAL |
| Lease recovery | Repeated expired lease recovery or lease-fencing conflict | PENDING APPROVAL |
| Database capacity | Connection saturation, storage pressure, slow queries and lock waits | PENDING APPROVAL |
| Security events | Repeated authentication failures, authorization denials, unusual privileged actions | PENDING APPROVAL |
| Document processing | Backlog age, repeated extraction failures, stuck jobs | PENDING APPROVAL |

### Alert content and delivery

- Alerts must include service, environment, severity, timestamp, request/job correlation ID, safe diagnostic code, and runbook link.
- Do not include citizen names, mobile numbers, email addresses, grievance narratives, document contents, tokens, passwords, keys, or raw provider errors.
- Define recipient/on-call ownership, quiet hours, escalation, deduplication, retry, acknowledgement, and incident closure before enabling delivery.
- Use a provider-neutral notification adapter; never publish to public/social channels from operational alerting.

## 5. Implementation gates

1. Approve data-class retention schedules and legal-hold rules.
2. Approve operational read permissions for job state, provenance, and health details.
3. Approve SLOs, alert thresholds, severity mapping, recipients, and on-call ownership.
4. Implement dry-run reporting and isolated tests for retention before any purge capability.
5. Implement metrics/heartbeat/queue-age instrumentation and test alert routing with synthetic events.
6. Complete security review, backup/restore exercise, deployment plan, and rollback procedure.
7. Enable retention and alert delivery only through a separately approved production change.

## 6. Current safety state

- No retention purge or anonymization job is implemented or running.
- No production monitoring/alert delivery is enabled.
- RSS worker remains disabled by default.
- Main database remains untouched; isolated test database verification does not authorize production migration.
