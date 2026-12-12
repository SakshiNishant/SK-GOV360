# Meta WhatsApp Cloud API Provider Setup

## Implemented provider adapters

- Notification delivery: allowlisted, server-rendered Meta WhatsApp template messages through Graph API.
- Contact verification OTP: Meta WhatsApp Cloud API Utility template sender (MetaWhatsAppOtpSender).
- Both adapters share the configured sender phone-number ID, access token, API version and bounded network timeout.
- OTP sender accepts only E.164 destination and six-digit OTP, sends a configured template with one body text parameter, and never logs the OTP.
- Timeout, network loss, HTTP 5xx or malformed success response is marked outcome-unknown; do not resend automatically.
- HTTP 429 is the only provider response currently considered definitely rejected and eligible for bounded retry.
- Unit tests use a fake HTTP client; no Meta API request was made.

## Meta Business configuration required

Configure these values only in the local deployment secret store / .env on the authorized server. Do not paste access tokens or app secrets into ChatGPT or commit them:

- WHATSAPP_PHONE_NUMBER_ID: Meta WhatsApp Business phone-number ID.
- WHATSAPP_ACCESS_TOKEN: long-lived/system-user token with required WhatsApp messaging permissions.
- WHATSAPP_GRAPH_API_VERSION: currently supported Graph API version for the Meta app.
- WHATSAPP_OTP_TEMPLATE_NAME: exact approved Utility template name containing one body placeholder for the six-digit code.
- WHATSAPP_OTP_TEMPLATE_LOCALE: exact Meta language code, e.g. mr, hi, or en.
- WHATSAPP_APPROVED_TEMPLATES_JSON: JSON allowlist for transactional notification templates.
- NOTIFICATION_CONTACT_ENCRYPTION_KEY and NOTIFICATION_CONTACT_FINGERPRINT_KEY: independent random 32-byte base64url keys.

Meta Business Manager must have the sender number registered and the OTP / notification templates approved in the relevant locales. Template language codes and placeholder count must exactly match the approved Meta template.

## Activation sequence

1. Configure the sender and templates in Meta Business Manager.
2. Put the configuration into the server's secret store; keep the worker disabled.
3. Run a non-production smoke test to a staff-owned WhatsApp number with documented opt-in and an approved template.
4. Verify provider acceptance and status in Meta Business Manager.
5. Complete authorized API/UI consent and contact verification flows plus operator reconciliation for outcome-unknown results.
6. Perform recipient-consent dry run and a reviewed staff pilot.
7. Only then explicitly enable the notification worker for the approved scope.

## Current state

- Meta notification and OTP adapters are implemented and unit tested.
- Provider configuration has not been loaded; no credentials have been inspected.
- No live Meta request, OTP or message has been sent.
- Worker remains disabled (NOTIFICATION_DELIVERY_ENABLED=false).
- Main database remains untouched.
