import { Globe, Lock, Moon, ShieldCheck, Sun } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError, type Language } from "../api";
import { useAuth } from "../auth/AuthContext";
import { AlertBanner, Button, Card, CardBody, InputField } from "../components/ui";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";

export function LoginPage() {
  const { status, login, sessionExpiredNotice, clearSessionExpiredNotice } = useAuth();
  const { language, setLanguage, t, formatMessage } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();

  const [identity, setIdentity] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ identity?: string; password?: string }>({});

  if (status === "authenticated") {
    const redirectTo =
      (location.state as { from?: string } | null)?.from && (location.state as { from?: string }).from !== "/login"
        ? (location.state as { from: string }).from
        : "/dashboard";
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    clearSessionExpiredNotice();
    setErrorMessage(null);

    const nextErrors: { identity?: string; password?: string } = {};
    if (identity.trim().length < 3) {
      nextErrors.identity = t.auth.identityMinLength;
    }
    if (password.length < 1) {
      nextErrors.password = t.auth.passwordRequired;
    }
    setFieldErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      return;
    }

    setSubmitting(true);
    try {
      await login(identity, password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : "/dashboard", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          setErrorMessage(
            formatMessage(t.auth.rateLimited, { seconds: err.retryAfterSeconds ?? 60 }),
          );
        } else if (err.status === 401) {
          setErrorMessage(t.auth.invalidCredentials);
        } else {
          setErrorMessage(err.detail);
        }
      } else {
        setErrorMessage(t.common.errorTitle);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-between bg-[var(--bg-canvas)] px-4 py-6 sm:px-6">
      <div className="mx-auto flex w-full max-w-md items-center justify-between">
        <div className="flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1">
          <Globe className="h-3.5 w-3.5 text-[var(--text-muted)]" aria-hidden="true" />
          <select
            aria-label={t.app.language}
            value={language}
            onChange={(e) => setLanguage(e.target.value as Language)}
            className="bg-transparent text-xs font-medium text-[var(--text-primary)] focus:outline-none cursor-pointer"
          >
            <option value="mr" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">मराठी</option>
            <option value="hi" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">हिन्दी</option>
            <option value="en" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">English</option>
          </select>
        </div>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={t.app.switchTheme}
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] cursor-pointer"
        >
          {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>
      </div>

      <div className="mx-auto my-8 w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-[var(--accent-primary)] text-lg font-bold text-white shadow-sm">
            SK
          </div>
          <h1 className="text-xl font-bold tracking-tight text-[var(--text-primary)] sm:text-2xl">
            {t.auth.signInTitle}
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] sm:text-sm">
            {t.auth.signInSubtitle}
          </p>
        </div>

        <Card>
          <CardBody className="space-y-4 p-5 sm:p-6">
            {sessionExpiredNotice && (
              <AlertBanner tone="warning">{t.auth.sessionExpired}</AlertBanner>
            )}
            {errorMessage && <AlertBanner tone="danger">{errorMessage}</AlertBanner>}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <InputField
                label={t.auth.identity}
                placeholder={t.auth.identityPlaceholder}
                autoComplete="username"
                requiredMark
                value={identity}
                onChange={(e) => setIdentity(e.target.value)}
                error={fieldErrors.identity}
              />

              <InputField
                label={t.auth.password}
                type="password"
                placeholder={t.auth.passwordPlaceholder}
                autoComplete="current-password"
                requiredMark
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={fieldErrors.password}
              />

              <Button
                type="submit"
                loading={submitting}
                className="w-full"
                size="lg"
                icon={<Lock className="h-4 w-4" />}
              >
                {submitting ? t.auth.signingIn : t.auth.signInButton}
              </Button>
            </form>

            <div className="flex items-center gap-2 border-t border-[var(--border-subtle)] pt-3 text-[11px] text-[var(--text-muted)]">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
              <span>{t.app.constituencyTag}</span>
            </div>
          </CardBody>
        </Card>
      </div>

      <p className="text-center text-xs text-[var(--text-muted)]">{t.app.subtitle}</p>
    </div>
  );
}
