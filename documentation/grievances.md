# Citizen grievance workflow

## Data protection

Grievance contact details, subject, narrative, and resolution summary are encrypted in the application before they reach PostgreSQL. The service uses AES-256-GCM with a fresh random nonce and purpose-specific authenticated data. Only versioned ciphertext is stored in the grievance table. Citizen fields and case text are not copied into audit records.

Set `GRIEVANCE_ENCRYPTION_KEY` to a base64url-encoded, cryptographically random 32-byte key in the deployment secret manager. Configuration validation rejects malformed encodings, wrong key lengths, and very low-diversity placeholder keys. A local development key can be generated with:

```powershell
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Do not commit the generated key or put it in source control, logs, tickets, or chat. Back it up separately from the database. Losing the key makes encrypted grievance content unreadable. The envelope has a format version, not a key identifier. The current implementation has no online key rotation and changing the key directly will make existing records unreadable.

Key rotation therefore requires a dedicated offline re-encryption procedure before production data exists: pause grievance writes, take and verify a database backup, run a separately reviewed tool that decrypts with the old key and encrypts with the new key without logging plaintext, verify every non-null encrypted column by decrypting with the new key, then switch the deployment secret. Retain the old key until backups using it expire. Do not rotate by simply replacing the environment value. The offline tool and runbook are future operational work; online rotation is intentionally not implemented.

If the key is missing or malformed, create and protected-read endpoints fail closed with HTTP 503. Metadata listing and assignment/status updates that do not set protected resolution text remain available. Resolving a case requires the key because its resolution summary is encrypted.

## Permissions

- `grievances.view`: list and view case metadata.
- `grievances.manage`: create cases, assign them, and update workflow state.
- `grievances.contact.view`: view citizen name and contact details; also requires `grievances.view`.
- `grievances.content.view`: view subject, narrative, and resolution summary; also requires `grievances.view`.

Protected reads create audit events containing the actor, case reference, request ID, and access action. The protected values themselves are excluded from audit payloads.

## Workflow endpoints

- `GET /api/v1/grievances`: metadata list with optional constituency/status filters and bounded pagination.
- `POST /api/v1/grievances`: office-entered case creation.
- `GET /api/v1/grievances/{id}`: metadata only.
- `GET /api/v1/grievances/{id}/contact`: protected contact data.
- `GET /api/v1/grievances/{id}/content`: protected case narrative and resolution.
- `PATCH /api/v1/grievances/{id}`: assign a department/user or move the case through validated states.

Case status transitions are validated in the service, and writes lock the case row before applying workflow changes. The database also enforces the allowed status, priority, language, channel, reference-code, and constituency/area relationship constraints.

## Future dependency: public citizen intake

The public self-service intake portal is not implemented in this increment. Before exposing intake without staff authentication, add abuse/rate controls and bot protection, explicit consent and retention rules, safe attachment scanning, an unguessable status-lookup mechanism that cannot enumerate cases, and multilingual citizen-facing flows. Notification channels must require and record consent. The portal must use the same encryption boundary and redacted validation errors as this API.

Document attachments, citizen notifications, department response tracking, and configurable SLA policies are also future work.
