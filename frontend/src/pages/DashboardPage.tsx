import {
  Activity,
  ArrowRight,
  Building2,
  CheckSquare,
  ClipboardList,
  FileText,
  Hammer,
  MapPin,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useState, type ComponentType } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  adminApi,
  constituencyApi,
  departmentsApi,
  developmentWorksApi,
  documentsApi,
  grievancesApi,
  officeTasksApi,
  type AuditLogItem,
  type Constituency,
  type Department,
  type DevelopmentWork,
  type DocumentItem,
  type Grievance,
  type OfficeTask,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  PageHeader,
  StatusBadge,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime } from "../utils/format";

type SliceState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "forbidden" }
  | { status: "error"; message: string };

function mapError<T>(err: unknown, fallback: string): SliceState<T> {
  if (err instanceof ApiError && err.status === 403) {
    return { status: "forbidden" };
  }
  if (err instanceof ApiError) {
    return { status: "error", message: err.detail };
  }
  return { status: "error", message: fallback };
}

function StatusBreakdownBars({
  counts,
  total,
}: {
  counts: Array<{ key: string; label: string; count: number; colorClass: string }>;
  total: number;
}) {
  if (total === 0) return null;
  return (
    <div className="space-y-2.5">
      {counts.map((item) => {
        const pct = Math.round((item.count / total) * 100);
        return (
          <div key={item.key} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[var(--text-secondary)]">{item.label}</span>
              <span className="font-semibold text-[var(--text-primary)]">
                {item.count} ({pct}%)
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
              <div
                className={`h-full rounded-full transition-all ${item.colorClass}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function DashboardPage() {
  const { profile, hasPermission } = useAuth();
  const { language, t } = useI18n();

  const [constituencies, setConstituencies] = useState<SliceState<Constituency[]>>({ status: "idle" });
  const [departments, setDepartments] = useState<SliceState<Department[]>>({ status: "idle" });
  const [grievances, setGrievances] = useState<SliceState<Grievance[]>>({ status: "idle" });
  const [tasks, setTasks] = useState<SliceState<OfficeTask[]>>({ status: "idle" });
  const [overdueTasks, setOverdueTasks] = useState<SliceState<OfficeTask[]>>({ status: "idle" });
  const [works, setWorks] = useState<SliceState<DevelopmentWork[]>>({ status: "idle" });
  const [delayedWorks, setDelayedWorks] = useState<SliceState<DevelopmentWork[]>>({ status: "idle" });
  const [documents, setDocuments] = useState<SliceState<DocumentItem[]>>({ status: "idle" });
  const [auditLogs, setAuditLogs] = useState<SliceState<{ total: number; items: AuditLogItem[] }>>({
    status: "idle",
  });

  const loadAll = useCallback(async () => {
    const jobs: Promise<void>[] = [];

    if (hasPermission("constituency.view")) {
      setConstituencies({ status: "loading" });
      jobs.push(
        constituencyApi
          .list()
          .then((data) => setConstituencies({ status: "ready", data }))
          .catch((e) => setConstituencies(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("departments.view")) {
      setDepartments({ status: "loading" });
      jobs.push(
        departmentsApi
          .list(false)
          .then((data) => setDepartments({ status: "ready", data }))
          .catch((e) => setDepartments(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("grievances.view")) {
      setGrievances({ status: "loading" });
      jobs.push(
        grievancesApi
          .list({ limit: 100, offset: 0 })
          .then((data) => setGrievances({ status: "ready", data }))
          .catch((e) => setGrievances(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("office_tasks.view")) {
      setTasks({ status: "loading" });
      setOverdueTasks({ status: "loading" });
      jobs.push(
        officeTasksApi
          .list({ limit: 100, offset: 0 })
          .then((data) => setTasks({ status: "ready", data }))
          .catch((e) => setTasks(mapError(e, t.dashboard.moduleUnavailable))),
      );
      jobs.push(
        officeTasksApi
          .list({ overdue: true, limit: 100, offset: 0 })
          .then((data) => setOverdueTasks({ status: "ready", data }))
          .catch((e) => setOverdueTasks(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("development.view")) {
      setWorks({ status: "loading" });
      setDelayedWorks({ status: "loading" });
      jobs.push(
        developmentWorksApi
          .list({ limit: 100, offset: 0 })
          .then((data) => setWorks({ status: "ready", data }))
          .catch((e) => setWorks(mapError(e, t.dashboard.moduleUnavailable))),
      );
      jobs.push(
        developmentWorksApi
          .list({ delayed: true, limit: 100, offset: 0 })
          .then((data) => setDelayedWorks({ status: "ready", data }))
          .catch((e) => setDelayedWorks(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("documents.view")) {
      setDocuments({ status: "loading" });
      jobs.push(
        documentsApi
          .list(0, 100)
          .then((res) => setDocuments({ status: "ready", data: res.items }))
          .catch((e) => setDocuments(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    if (hasPermission("audit.view")) {
      setAuditLogs({ status: "loading" });
      jobs.push(
        adminApi
          .listAuditLogs({ page: 1, page_size: 6 })
          .then((res) => setAuditLogs({ status: "ready", data: { total: res.total, items: res.items } }))
          .catch((e) => setAuditLogs(mapError(e, t.dashboard.moduleUnavailable))),
      );
    }

    await Promise.all(jobs);
  }, [hasPermission, t.dashboard.moduleUnavailable]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const summaryCards: Array<{
    key: string;
    title: string;
    to: string;
    icon: ComponentType<{ className?: string }>;
    permitted: boolean;
    state: SliceState<unknown>;
    value: string;
    subtext?: string;
  }> = [
    {
      key: "constituencies",
      title: t.dashboard.constituenciesCard,
      to: "/constituencies",
      icon: MapPin,
      permitted: hasPermission("constituency.view"),
      state: constituencies,
      value: constituencies.status === "ready" ? String(constituencies.data.length) : "—",
    },
    {
      key: "departments",
      title: t.dashboard.departmentsCard,
      to: "/departments",
      icon: Building2,
      permitted: hasPermission("departments.view"),
      state: departments,
      value: departments.status === "ready" ? String(departments.data.length) : "—",
    },
    {
      key: "grievances",
      title: t.dashboard.grievancesCard,
      to: "/grievances",
      icon: ClipboardList,
      permitted: hasPermission("grievances.view"),
      state: grievances,
      value: grievances.status === "ready" ? String(grievances.data.length) : "—",
      subtext:
        grievances.status === "ready"
          ? `${t.dashboard.pendingGrievances}: ${
              grievances.data.filter((g) => !["resolved", "closed", "rejected"].includes(g.status)).length
            } • ${t.dashboard.resolvedGrievances}: ${
              grievances.data.filter((g) => ["resolved", "closed"].includes(g.status)).length
            }`
          : undefined,
    },
    {
      key: "tasks",
      title: t.dashboard.officeTasksCard,
      to: "/office-tasks",
      icon: CheckSquare,
      permitted: hasPermission("office_tasks.view"),
      state: tasks,
      value: tasks.status === "ready" ? String(tasks.data.length) : "—",
      subtext:
        overdueTasks.status === "ready"
          ? `${t.dashboard.overdueTasks}: ${overdueTasks.data.length}`
          : undefined,
    },
    {
      key: "works",
      title: t.dashboard.devWorksCard,
      to: "/development-works",
      icon: Hammer,
      permitted: hasPermission("development.view"),
      state: works,
      value: works.status === "ready" ? String(works.data.length) : "—",
      subtext:
        works.status === "ready"
          ? `${t.dashboard.completedWorks}: ${
              works.data.filter((w) => ["completed", "closed"].includes(w.status)).length
            }${
              delayedWorks.status === "ready"
                ? ` • ${t.dashboard.delayedWorks}: ${delayedWorks.data.length}`
                : ""
            }`
          : undefined,
    },
    {
      key: "documents",
      title: t.dashboard.documentsCard,
      to: "/documents",
      icon: FileText,
      permitted: hasPermission("documents.view"),
      state: documents,
      value: documents.status === "ready" ? String(documents.data.length) : "—",
    },
  ];

  const authorizedCards = summaryCards.filter((card) => card.permitted);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.dashboard.title}
        subtitle={t.dashboard.subtitle}
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
            icon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            {t.common.refresh}
          </Button>
        }
      />

      {profile && !profile.scope_assignments_enabled && (
        <AlertBanner tone="info">{t.app.scopeDisabledNotice}</AlertBanner>
      )}

      {/* KPI Cards */}
      {authorizedCards.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {authorizedCards.map((card) => {
            const Icon = card.icon;
            return (
              <Card key={card.key} className="transition-colors hover:border-[var(--border-strong)]">
                <CardBody className="flex flex-col justify-between gap-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <p className="text-xs font-medium text-[var(--text-muted)]">{card.title}</p>
                      {card.state.status === "loading" ? (
                        <div className="h-7 w-16 animate-pulse rounded bg-[var(--bg-subtle)]" />
                      ) : card.state.status === "ready" ? (
                        <p className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
                          {card.value}
                        </p>
                      ) : card.state.status === "forbidden" ? (
                        <Badge tone="warning">{t.common.accessDeniedTitle}</Badge>
                      ) : card.state.status === "error" ? (
                        <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
                          {t.common.unavailableTitle}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-2.5 text-xs">
                    <span className="truncate text-[var(--text-muted)]">
                      {card.state.status === "error"
                        ? card.state.message
                        : card.subtext ?? "—"}
                    </span>
                    <Link
                      to={card.to}
                      className="inline-flex shrink-0 items-center gap-1 font-medium text-[var(--accent-primary)] hover:underline"
                    >
                      <span>{t.common.viewDetails}</span>
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                </CardBody>
              </Card>
            );
          })}
        </div>
      )}

      {/* Breakdown Charts (only when real data exists) */}
      <div className="grid gap-4 lg:grid-cols-2">
        {grievances.status === "ready" && grievances.data.length > 0 && (
          <Card>
            <CardHeader title={t.dashboard.grievanceBreakdown} />
            <CardBody>
              <StatusBreakdownBars
                total={grievances.data.length}
                counts={[
                  {
                    key: "submitted",
                    label: t.statuses.submitted,
                    count: grievances.data.filter((g) => g.status === "submitted").length,
                    colorClass: "bg-blue-500",
                  },
                  {
                    key: "in_progress",
                    label: `${t.statuses.triaged} / ${t.statuses.in_progress} / ${t.statuses.waiting_on_department}`,
                    count: grievances.data.filter((g) =>
                      ["triaged", "in_progress", "waiting_on_department"].includes(g.status),
                    ).length,
                    colorClass: "bg-amber-500",
                  },
                  {
                    key: "resolved",
                    label: `${t.statuses.resolved} / ${t.statuses.closed}`,
                    count: grievances.data.filter((g) =>
                      ["resolved", "closed"].includes(g.status),
                    ).length,
                    colorClass: "bg-emerald-500",
                  },
                  {
                    key: "rejected",
                    label: t.statuses.rejected,
                    count: grievances.data.filter((g) => g.status === "rejected").length,
                    colorClass: "bg-red-500",
                  },
                ]}
              />
            </CardBody>
          </Card>
        )}

        {works.status === "ready" && works.data.length > 0 && (
          <Card>
            <CardHeader title={t.dashboard.worksBreakdown} />
            <CardBody>
              <StatusBreakdownBars
                total={works.data.length}
                counts={[
                  {
                    key: "planned",
                    label: t.statuses.planned,
                    count: works.data.filter((w) => w.status === "planned").length,
                    colorClass: "bg-slate-500",
                  },
                  {
                    key: "in_progress",
                    label: t.statuses.in_progress,
                    count: works.data.filter((w) => w.status === "in_progress").length,
                    colorClass: "bg-blue-500",
                  },
                  {
                    key: "on_hold",
                    label: t.statuses.on_hold,
                    count: works.data.filter((w) => w.status === "on_hold").length,
                    colorClass: "bg-amber-500",
                  },
                  {
                    key: "completed",
                    label: `${t.statuses.completed} / ${t.statuses.closed}`,
                    count: works.data.filter((w) =>
                      ["completed", "closed"].includes(w.status),
                    ).length,
                    colorClass: "bg-emerald-500",
                  },
                ]}
              />
            </CardBody>
          </Card>
        )}

        {tasks.status === "ready" && tasks.data.length > 0 && (
          <Card>
            <CardHeader title={t.dashboard.tasksBreakdown} />
            <CardBody>
              <StatusBreakdownBars
                total={tasks.data.length}
                counts={[
                  {
                    key: "open",
                    label: t.statuses.open,
                    count: tasks.data.filter((item) => item.status === "open").length,
                    colorClass: "bg-blue-500",
                  },
                  {
                    key: "in_progress",
                    label: t.statuses.in_progress,
                    count: tasks.data.filter((item) => item.status === "in_progress").length,
                    colorClass: "bg-amber-500",
                  },
                  {
                    key: "blocked",
                    label: t.statuses.blocked,
                    count: tasks.data.filter((item) => item.status === "blocked").length,
                    colorClass: "bg-red-500",
                  },
                  {
                    key: "completed",
                    label: `${t.statuses.completed} / ${t.statuses.closed}`,
                    count: tasks.data.filter((item) =>
                      ["completed", "closed"].includes(item.status),
                    ).length,
                    colorClass: "bg-emerald-500",
                  },
                ]}
              />
            </CardBody>
          </Card>
        )}
      </div>

      {/* Recent Audit Activity */}
      {hasPermission("audit.view") && (
        <Card>
          <CardHeader
            title={t.dashboard.recentAuditTitle}
            action={
              <Link
                to="/admin/audit"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-primary)] hover:underline"
              >
                <span>{t.common.viewDetails}</span>
                <ArrowRight className="h-3 w-3" />
              </Link>
            }
          />
          <CardBody className="p-0">
            {auditLogs.status === "loading" && (
              <p className="p-4 text-xs text-[var(--text-muted)]">{t.common.loading}</p>
            )}
            {auditLogs.status === "error" && (
              <p className="p-4 text-xs text-red-600 dark:text-red-400">{auditLogs.message}</p>
            )}
            {auditLogs.status === "ready" && auditLogs.data.items.length === 0 && (
              <p className="p-4 text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            )}
            {auditLogs.status === "ready" && auditLogs.data.items.length > 0 && (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {auditLogs.data.items.map((log) => (
                  <li key={log.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs sm:px-5">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <Activity className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                      <div className="min-w-0">
                        <p className="truncate font-medium text-[var(--text-primary)]">
                          {log.action} • {log.module}
                        </p>
                        <p className="truncate text-[var(--text-muted)]">
                          {log.full_name || log.username || log.user_id || "System"}
                          {log.description ? ` — ${log.description}` : ""}
                        </p>
                      </div>
                    </div>
                    <StatusBadge status={log.module.toLowerCase()} />
                    <span className="text-[11px] text-[var(--text-muted)]">
                      {formatDateTime(log.created_at, language)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      )}
    </div>
  );
}
