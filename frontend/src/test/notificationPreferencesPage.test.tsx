import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { NotificationPreferencesPage } from "../pages/NotificationPreferencesPage";

const mocks = vi.hoisted(() => ({
  getMine: vi.fn(), setConsent: vi.fn(), beginContactVerification: vi.fn(),
  verifyContact: vi.fn(), revokeContact: vi.fn(),
}));

vi.mock("../api", () => ({
  notificationPreferencesApi: {
    getMine: mocks.getMine, setConsent: mocks.setConsent,
    beginContactVerification: mocks.beginContactVerification,
    verifyContact: mocks.verifyContact, revokeContact: mocks.revokeContact,
  },
}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({}) }));
vi.mock("../i18n", async () => {
  const { en } = await vi.importActual<typeof import("../i18n/en")>("../i18n/en");
  return { useI18n: () => ({ t: en, language: "en" }) };
});

const preferences = {
  channel: "whatsapp" as const, consent_status: "unknown" as const,
  contact_verified: false, contact_id: null, verified_at: null,
  otp_verification_available: false, delivery_enabled: false,
};

describe("Notification Preferences UI", () => {
  beforeEach(() => {
    mocks.getMine.mockResolvedValue(preferences);
    mocks.setConsent.mockResolvedValue({ consent_status: "allowed" });
  });
  afterEach(() => vi.clearAllMocks());

  it("shows honest disabled states and lets the signed-in user record consent", async () => {
    render(<MemoryRouter><NotificationPreferencesPage /></MemoryRouter>);
    expect(await screen.findByText("OTP delivery is not configured yet. Contact verification is temporarily unavailable.")).toBeInTheDocument();
    expect(screen.getByText("Disabled")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Allow WhatsApp notifications" }));
    await waitFor(() => expect(mocks.setConsent).toHaveBeenCalledWith(true));
    expect(await screen.findByText("WhatsApp notification consent recorded.")).toBeInTheDocument();
  });

  it("does not enable the OTP action when the provider is unavailable", async () => {
    render(<MemoryRouter><NotificationPreferencesPage /></MemoryRouter>);
    const phone = await screen.findByLabelText("WhatsApp number (international format)");
    fireEvent.change(phone, { target: { value: "+919876543210" } });
    expect(screen.getByRole("button", { name: "Send verification code" })).toBeDisabled();
    expect(mocks.beginContactVerification).not.toHaveBeenCalled();
  });
});
