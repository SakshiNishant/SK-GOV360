# Notification Delivery Readiness and Operations

## Implemented backend

- Consent ledger: append-only records for recipient, channel, allowed/denied/revoked status, source, evidence reference, recorder, effective time and optional expiry. Only explicit, current affirmative consent allows delivery. Future-effective entries do not take effect early; expired consent returns UNKNOWN.
- Consent recording writes an audit event in the same transaction. The application role has SELECT/INSERT only on consent records.
- Verified WhatsApp destinations: AES-256-GCM encrypted E.164 number, separate keyed HMAC fingerprint and purpose-derived OTP digest key. OTP expires after five minutes, has a five-attempt lockout, and challenge creation is limited to five per user per hour. New challenges cancel earlier pending challenges. Contact verification/revocation is audited without logging number or OTP.
- Resolver returns only an OTP-verified destination belonging to an active user. It never reads or falls back to core.users.mobile.
- Durable PostgreSQL outbox: queued, processing, delivered, failed, cancelled and outcome_unknown states; idempotency key, bounded attempts, next-attempt time, worker ID, lease generation/expiry, provider message ID and delivered timestamp.
- Claims use FOR UPDATE SKIP LOCKED. Every state transition is fenced by notification ID, worker ID, lease generation and unexpired lease. Transitions and lease-expiry recovery are audited transactionally.
- An expired lease or ambiguous provider outcome becomes outcome_unknown and is never automatically resent. Only a provider-confirmed 429 rejection is eligible for bounded retry; 5xx, timeout, network loss or malformed success response are treated as ambiguous.
- Only explicitly allowlisted server-rendered WhatsApp templates can be sent. No arbitrary message body is accepted by the adapter.
- Standalone worker composition and scheduler are separate from FastAPI startup. NOTIFICATION_DELIVERY_ENABLED defaults to false.

## Configuration required before activation

- NOTIFICATION_CONTACT_ENCRYPTION_KEY and NOTIFICATION_CONTACT_FINGERPRINT_KEY: two separate cryptographically random 32-byte base64url keys stored in the deployment secret store.
- WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_ACCESS_TOKEN and WHATSAPP_GRAPH_API_VERSION: valid Meta WhatsApp Business configuration.
- WHATSAPP_APPROVED_TEMPLATES_JSON: non-empty allowlist keyed as template_key|locale, with Meta-approved template name and approved components.
- An independently verified OTP sender must be injected for contact challenges; this sender is not yet connected to a live provider.
- Authorized API/UI workflows for consent capture and contact challenge/verification/revocation remain to be added.
- An operator reconciliation workflow for outcome_unknown remains required before those records can be safely resolved.

## Verification — 2026-12-11

- Focused notification/WhatsApp unit suite: 42 passed.
- Isolated PostgreSQL queue/contact/consent acceptance: 5 passed.
- Full backend unit + integration regression: 820 passed, 7 skipped, 2 expected duplicate-ZIP-fixture warnings.
- OpenAPI import: 75 paths.
- Alembic source head and isolated test database revision: fa1d8c4e2b70.
- Pending migrations were applied only to sk_gov360_test. Database and revision were re-read after migration. Main sk_gov360 was not accessed or modified.
- No real OTP, WhatsApp API request or notification was sent. Meta credentials and encryption keys were not inspected. Worker remains disabled.

## Safety and operational limits

- No message body, citizen narrative, phone number or OTP is stored in the notification outbox or audit metadata.
- Consent evidence references must resolve to a controlled evidence register; arbitrary references are not sufficient operational evidence.
- No live worker activation, production migration, deployment, external publication or actual recipient message has occurred.
- Do not enable delivery until API/UI workflows, OTP sender, Meta-approved templates, credentials, outcome reconciliation and a recipient-consent dry run are complete.

## Meta live-provider adapter continuation

- Added MetaWhatsAppOtpSender using a configured Meta-approved Utility template with one six-digit body placeholder; this connects the OTP service contract to the same Graph API sender.
- Added fail-closed provider factory build_whatsapp_otp_sender and configuration fields WHATSAPP_OTP_TEMPLATE_NAME / WHATSAPP_OTP_TEMPLATE_LOCALE.
- OTP sender validates E.164 destination and six-digit code, returns Meta wamid, sanitizes errors and marks timeouts/5xx/malformed responses outcome_unknown.
- Focused provider/contact/worker regression after OTP adapter: 29 passed.
- No provider credentials were inspected and no live API request was sent. Provider setup instructions: documentation/META_WHATSAPP_PROVIDER_SETUP.md.
- Authorized contact/consent API/UI and manual outcome_unknown reconciliation remain required before office use.
