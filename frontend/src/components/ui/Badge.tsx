import type { ReactNode } from "react";
import { useI18n } from "../../i18n";

export type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral:
    "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  info: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800/80",
  success:
    "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/80",
  warning:
    "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/80",
  danger:
    "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
};

export function Badge({
  tone = "neutral",
  children,
  className = "",
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, BadgeTone> = {
  submitted: "info",
  triaged: "info",
  open: "info",
  planned: "neutral",
  pending: "neutral",
  draft: "neutral",
  in_progress: "warning",
  processing: "warning",
  waiting_on_department: "warning",
  on_hold: "warning",
  blocked: "danger",
  failed: "danger",
  rejected: "danger",
  cancelled: "neutral",
  skipped: "neutral",
  resolved: "success",
  completed: "success",
  active: "success",
  closed: "neutral",
  archived: "neutral",
};

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  const label = (t.statuses as Record<string, string>)[status] ?? status;
  return <Badge tone={STATUS_TONE[status] ?? "neutral"}>{label}</Badge>;
}

const PRIORITY_TONE: Record<string, BadgeTone> = {
  low: "neutral",
  normal: "info",
  high: "warning",
  urgent: "danger",
};

export function PriorityBadge({ priority }: { priority: string }) {
  const { t } = useI18n();
  const label = (t.priorities as Record<string, string>)[priority] ?? priority;
  return <Badge tone={PRIORITY_TONE[priority] ?? "neutral"}>{label}</Badge>;
}
