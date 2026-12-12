import { AlertCircle, CheckCircle2, Info, Lock, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { useI18n } from "../../i18n";
import { Button } from "./Button";

export function LoadingState({ message }: { message?: string }) {
  const { t } = useI18n();
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6 py-12 text-center"
    >
      <span
        aria-hidden="true"
        className="h-7 w-7 animate-spin rounded-full border-2 border-[var(--accent-primary)] border-t-transparent"
      />
      <p className="text-sm text-[var(--text-secondary)]">{message ?? t.common.loading}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-10 text-center">
      {icon && <div className="text-[var(--text-muted)]">{icon}</div>}
      <p className="text-sm font-semibold text-[var(--text-primary)]">{title ?? t.common.noData}</p>
      <p className="max-w-md text-xs text-[var(--text-muted)]">
        {description ?? t.common.noDataHint}
      </p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title,
  description,
  onRetry,
  isForbidden = false,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
  isForbidden?: boolean;
}) {
  const { t } = useI18n();
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center gap-3 rounded-xl border border-red-200 bg-red-50/70 px-6 py-10 text-center dark:border-red-900/60 dark:bg-red-950/30"
    >
      {isForbidden ? (
        <Lock className="h-7 w-7 text-amber-600 dark:text-amber-400" aria-hidden="true" />
      ) : (
        <AlertCircle className="h-7 w-7 text-red-600 dark:text-red-400" aria-hidden="true" />
      )}
      <div className="space-y-1">
        <p className="text-sm font-semibold text-[var(--text-primary)]">
          {title ?? (isForbidden ? t.common.accessDeniedTitle : t.common.errorTitle)}
        </p>
        {description && <p className="max-w-lg text-xs text-[var(--text-secondary)]">{description}</p>}
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry} icon={<RefreshCw className="h-3.5 w-3.5" />}>
          {t.common.retry}
        </Button>
      )}
    </div>
  );
}

export function AlertBanner({
  tone = "info",
  title,
  children,
  className = "",
}: {
  tone?: "info" | "warning" | "danger" | "success";
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  const styles = {
    info: "border-blue-200 bg-blue-50/80 text-blue-900 dark:border-blue-900/70 dark:bg-blue-950/40 dark:text-blue-100",
    warning:
      "border-amber-200 bg-amber-50/80 text-amber-950 dark:border-amber-900/70 dark:bg-amber-950/40 dark:text-amber-100",
    danger:
      "border-red-200 bg-red-50/80 text-red-950 dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-100",
    success:
      "border-emerald-200 bg-emerald-50/80 text-emerald-950 dark:border-emerald-900/70 dark:bg-emerald-950/40 dark:text-emerald-100",
  }[tone];

  const Icon = tone === "success" ? CheckCircle2 : tone === "info" ? Info : AlertCircle;

  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs ${styles} ${className}`}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-0.5">
        {title && <p className="font-semibold">{title}</p>}
        <div className="leading-relaxed">{children}</div>
      </div>
    </div>
  );
}
