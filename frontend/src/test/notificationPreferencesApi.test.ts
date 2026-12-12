import { afterEach, describe, expect, it, vi } from "vitest";
import { notificationPreferencesApi } from "../api/notificationPreferences";

describe("Notification preferences API", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("loads only the authenticated user's own preferences", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      channel: "whatsapp", consent_status: "unknown", contact_verified: false,
      contact_id: null, verified_at: null, otp_verification_available: false,
      delivery_enabled: false,
    }), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const result = await notificationPreferencesApi.getMine();
    expect(result.consent_status).toBe("unknown");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/notifications/me");
  });

  it("records consent as an explicit PUT action", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ consent_status: "allowed" }), {
      status: 200, headers: { "content-type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);
    await notificationPreferencesApi.setConsent(true);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("PUT");
    expect(JSON.parse(String(init.body))).toEqual({ enabled: true });
  });

  it("starts verification with an E.164 destination and verifies the challenge", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ challenge_id: "challenge-1", expires_at: "2026-12-11T12:05:00Z" }), {
        status: 201, headers: { "content-type": "application/json" },
      }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ contact_verified: true }), {
        status: 200, headers: { "content-type": "application/json" },
      }));
    vi.stubGlobal("fetch", fetchMock);
    await notificationPreferencesApi.beginContactVerification("+919876543210");
    await notificationPreferencesApi.verifyContact("challenge-1", "123456");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/notifications/me/whatsapp/challenges");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/notifications/me/whatsapp/challenges/verify");
  });
});
