import { useCallback, useEffect, useState, type FormEvent } from "react";
import { BellRing, CheckCircle2, MessageCircle, RefreshCw, ShieldCheck, Smartphone } from "lucide-react";
import {
  notificationPreferencesApi,
  type NotificationPreferenceStatus,
} from "../api";
import { ApiError } from "../api/client";
import {
  AlertBanner, Badge, Button, Card, CardBody, CardHeader,
  InputField, PageHeader, LoadingState,
} from "../components/ui";
import { useI18n } from "../i18n";

export function NotificationPreferencesPage() {
  const { t } = useI18n();
  const copy = t.notificationPreferences;
  const [data, setData] = useState<NotificationPreferenceStatus | null>(null);
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await notificationPreferencesApi.getMine());
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.loadError);
    } finally {
      setLoading(false);
    }
  }, [copy.loadError]);

  useEffect(() => { void load(); }, [load]);

  async function changeConsent(enabled: boolean) {
    setBusy(true); setError(""); setNotice("");
    try {
      await notificationPreferencesApi.setConsent(enabled);
      setNotice(enabled ? copy.consentEnabled : copy.consentRevoked);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.actionError);
    } finally { setBusy(false); }
  }

  async function beginVerification(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await notificationPreferencesApi.beginContactVerification(phone.trim());
      setChallengeId(result.challenge_id);
      setOtp("");
      setNotice(copy.otpSent);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 503
        ? copy.otpUnavailable
        : err instanceof ApiError && err.status === 429
          ? copy.rateLimited
          : err instanceof Error ? err.message : copy.actionError);
    } finally { setBusy(false); }
  }

  async function verifyContact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!challengeId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await notificationPreferencesApi.verifyContact(challengeId, otp.trim());
      setChallengeId(""); setOtp(""); setPhone("");
      setNotice(copy.contactVerified);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.actionError);
    } finally { setBusy(false); }
  }

  async function revokeContact() {
    if (!window.confirm(copy.confirmRevokeContact)) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await notificationPreferencesApi.revokeContact();
      setNotice(copy.contactRevoked);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.actionError);
    } finally { setBusy(false); }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={copy.title}
        subtitle={copy.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: copy.title }]}
        actions={<Button size="sm" variant="outline" onClick={() => void load()} icon={<RefreshCw className="h-3.5 w-3.5" />}>{t.common.refresh}</Button>}
      />
      {notice && <AlertBanner tone="success"><span className="inline-flex items-center gap-2"><CheckCircle2 className="h-4 w-4" />{notice}</span></AlertBanner>}
      {error && <AlertBanner tone="danger">{error}</AlertBanner>}
      {loading ? <LoadingState /> : data && (
        <>
          <AlertBanner tone="info">{copy.privacyNote}</AlertBanner>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader title={copy.consentTitle} subtitle={copy.consentSubtitle} />
              <CardBody className="space-y-4">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <BellRing className="h-5 w-5 text-[var(--text-muted)]" />
                    <span className="text-sm font-medium">{copy.currentConsent}</span>
                  </div>
                  <Badge tone={data.consent_status === "allowed" ? "success" : "neutral"}>
                    {data.consent_status === "allowed" ? copy.allowed : data.consent_status === "denied" ? copy.denied : copy.unknown}
                  </Badge>
                </div>
                <p className="text-xs text-[var(--text-secondary)]">{copy.consentEvidence}</p>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" loading={busy} disabled={busy || data.consent_status === "allowed"} onClick={() => void changeConsent(true)}>{copy.enableConsent}</Button>
                  <Button size="sm" variant="outline" loading={busy} disabled={busy || data.consent_status !== "allowed"} onClick={() => void changeConsent(false)}>{copy.withdrawConsent}</Button>
                </div>
              </CardBody>
            </Card>

            <Card>
              <CardHeader title={copy.contactTitle} subtitle={copy.contactSubtitle} />
              <CardBody className="space-y-4">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <Smartphone className="h-5 w-5 text-[var(--text-muted)]" />
                    <span className="text-sm font-medium">{copy.verificationStatus}</span>
                  </div>
                  <Badge tone={data.contact_verified ? "success" : "warning"}>{data.contact_verified ? copy.verified : copy.notVerified}</Badge>
                </div>
                {data.contact_verified && data.verified_at && (
                  <p className="text-xs text-[var(--text-secondary)]">{copy.verifiedOn}: {new Date(data.verified_at).toLocaleString()}</p>
                )}
                {data.contact_verified ? (
                  <Button size="sm" variant="outline" loading={busy} disabled={busy} onClick={() => void revokeContact()}>{copy.revokeContact}</Button>
                ) : (
                  <>
                    {!data.otp_verification_available && <AlertBanner tone="warning">{copy.otpUnavailable}</AlertBanner>}
                    <form onSubmit={beginVerification} className="space-y-3">
                      <InputField label={copy.phoneE164} value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+919876543210" required minLength={9} maxLength={16} pattern="\+[1-9][0-9]{7,14}" />
                      <Button type="submit" size="sm" loading={busy} disabled={busy || !data.otp_verification_available || !/^\+[1-9][0-9]{7,14}$/.test(phone.trim())}>{copy.sendOtp}</Button>
                    </form>
                    {challengeId && (
                      <form onSubmit={verifyContact} className="space-y-3 border-t border-[var(--border-subtle)] pt-3">
                        <InputField label={copy.otpCode} value={otp} onChange={(event) => setOtp(event.target.value)} inputMode="numeric" maxLength={6} pattern="[0-9]{6}" required />
                        <Button type="submit" size="sm" loading={busy} disabled={busy || !/^[0-9]{6}$/.test(otp.trim())}>{copy.verifyOtp}</Button>
                      </form>
                    )}
                  </>
                )}
              </CardBody>
            </Card>
          </div>
          <Card>
            <CardHeader title={copy.deliveryTitle} />
            <CardBody className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-sm">
                <MessageCircle className="h-5 w-5 text-[var(--text-muted)]" />
                {copy.deliveryStatus}
              </div>
              <Badge tone={data.delivery_enabled ? "success" : "warning"}>{data.delivery_enabled ? copy.deliveryOn : copy.deliveryOff}</Badge>
              <p className="w-full text-xs text-[var(--text-secondary)]">{copy.deliveryNote}</p>
            </CardBody>
          </Card>
          <AlertBanner tone="info"><span className="inline-flex items-center gap-2"><ShieldCheck className="h-4 w-4 shrink-0" />{copy.selfServiceNote}</span></AlertBanner>
        </>
      )}
    </div>
  );
}
