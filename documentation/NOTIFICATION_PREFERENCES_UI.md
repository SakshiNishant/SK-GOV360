# WhatsApp Preferences UI and API

## User-facing workflow

The authenticated application navigation includes WhatsApp Preferences at /notification-preferences. The page is self-service and applies only to the signed-in user:

1. Read current WhatsApp consent and verified-contact state.
2. Explicitly allow or withdraw WhatsApp notification consent.
3. Enter an E.164 WhatsApp number and request an OTP.
4. Verify the OTP and store the destination encrypted.
5. Remove the verified destination.
6. Inspect whether the global delivery worker is enabled.

The page is available in Marathi, Hindi and English. It does not display the stored phone number after verification and never reads the profile mobile field as a WhatsApp destination.

## Authenticated API

- GET /api/v1/notifications/me — current user's consent/contact/delivery state.
- PUT /api/v1/notifications/me/consent — record explicit self-service allow or withdrawal. The recipient and actor IDs are always taken from the authenticated principal; the browser cannot nominate another user.
- POST /api/v1/notifications/me/whatsapp/challenges — request OTP for the current user's E.164 number.
- POST /api/v1/notifications/me/whatsapp/challenges/verify — verify a challenge belonging to the current user.
- DELETE /api/v1/notifications/me/whatsapp/contact — revoke the current user's verified contact.

No API accepts an arbitrary recipient user ID. OTP attempts and rate limits remain enforced by the repository. Contact details and OTP values are excluded from audit metadata.

## Provider gate

OTP sending uses the existing Meta WhatsApp Cloud adapter and a separately configured Meta-approved authentication/utility template. It requires the contact encryption keys, sender phone-number ID, access token, Graph API version and OTP template name. If any setting is absent or invalid, challenge creation returns HTTP 503 and the UI disables the OTP action. The profile mobile number is never used as a fallback.

The notification delivery worker remains disabled by default. User consent and verified contact registration do not themselves send office notifications or activate the delivery worker.

## Verification — 2026-12-11

- Notification preference API route tests: 3 passed.
- Full backend unit + integration suite: 827 passed, 7 skipped, 2 expected fixture warnings.
- Frontend suite: 19 files, 48 tests passed.
- TypeScript/Vite production build passed.
- ESLint passed.
- OpenAPI exposes all five self-service notification routes.
- No migration or main-database change was required for this UI/API integration. No live OTP or notification was sent.
