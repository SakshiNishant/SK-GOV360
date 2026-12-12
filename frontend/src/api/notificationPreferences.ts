import { apiRequest } from "./client";

export interface NotificationPreferenceStatus {
  channel: "whatsapp";
  consent_status: "allowed" | "denied" | "unknown";
  contact_verified: boolean;
  contact_id: string | null;
  verified_at: string | null;
  otp_verification_available: boolean;
  delivery_enabled: boolean;
}

export interface WhatsAppChallengeResult {
  challenge_id: string;
  expires_at: string;
}

export const notificationPreferencesApi = {
  getMine(): Promise<NotificationPreferenceStatus> {
    return apiRequest<NotificationPreferenceStatus>("/api/v1/notifications/me");
  },
  setConsent(enabled: boolean): Promise<{ consent_status: "allowed" | "denied" }> {
    return apiRequest("/api/v1/notifications/me/consent", {
      method: "PUT",
      body: { enabled },
    });
  },
  beginContactVerification(phone_e164: string): Promise<WhatsAppChallengeResult> {
    return apiRequest<WhatsAppChallengeResult>("/api/v1/notifications/me/whatsapp/challenges", {
      method: "POST",
      body: { phone_e164 },
    });
  },
  verifyContact(challenge_id: string, otp: string): Promise<{ contact_verified: boolean }> {
    return apiRequest("/api/v1/notifications/me/whatsapp/challenges/verify", {
      method: "POST",
      body: { challenge_id, otp },
    });
  },
  revokeContact(): Promise<void> {
    return apiRequest<void>("/api/v1/notifications/me/whatsapp/contact", {
      method: "DELETE",
    });
  },
};
