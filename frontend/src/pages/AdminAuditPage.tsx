import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { ApiError, adminApi, type AuditLogItem } from "../api";
import {
  Badge,
  Button,
  DataTable,
  InputField,
  PageHeader,
  PagePagination,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime } from "../utils/format";

export function AdminAuditPage() {
  const { language, t } = useI18n();

  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [moduleFilter, setModuleFilter] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.listAuditLogs({
        page,
        page_size: 20,
        module: moduleFilter.trim() || undefined,
        action: actionFilter.trim() || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [page, moduleFilter, actionFilter, dateFrom, dateTo, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  const columns: ColumnDef<AuditLogItem>[] = [
    {
      key: "time",
      header: t.common.createdAt,
      render: (row) => (
        <span className="text-xs whitespace-nowrap text-[var(--text-secondary)]">
          {formatDateTime(row.created_at, language)}
        </span>
      ),
    },
    {
      key: "module",
      header: t.admin.module,
      render: (row) => <Badge tone="info">{row.module}</Badge>,
    },
    {
      key: "action",
      header: t.admin.action,
      render: (row) => (
        <div className="space-y-0.5">
          <p className="font-mono text-xs font-semibold">{row.action}</p>
          {row.description && (
            <p className="text-xs text-[var(--text-muted)]">{row.description}</p>
          )}
        </div>
      ),
    },
    {
      key: "actor",
      header: t.admin.actor,
      render: (row) => (
        <div className="text-xs">
          <p className="font-medium">{row.full_name || row.username || "System"}</p>
          {row.ip_address && (
            <p className="font-mono text-[11px] text-[var(--text-muted)]">{row.ip_address}</p>
          )}
        </div>
      ),
    },
    {
      key: "record",
      header: t.admin.target,
      render: (row) => (
        <div className="font-mono text-[11px] text-[var(--text-muted)]">
          <p>{row.record_id || "—"}</p>
          {row.request_id && <p>{row.request_id.slice(0, 8)}…</p>}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.admin.auditTitle}
        subtitle={t.admin.auditSubtitle}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.administration },
          { label: t.nav.auditLogs },
        ]}
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void load()}
            icon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            {t.common.refresh}
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <InputField
          label={t.admin.module}
          placeholder="AUTH, GRIEVANCES..."
          value={moduleFilter}
          onChange={(e) => {
            setModuleFilter(e.target.value);
            setPage(1);
          }}
        />
        <InputField
          label={t.admin.action}
          placeholder="LOGIN, CREATE_USER..."
          value={actionFilter}
          onChange={(e) => {
            setActionFilter(e.target.value);
            setPage(1);
          }}
        />
        <InputField
          label={t.admin.dateFrom}
          type="date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
        />
        <InputField
          label={t.admin.dateTo}
          type="date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
        />
      </div>

      <DataTable
        columns={columns}
        rows={items}
        rowKey={(r) => String(r.id)}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-1.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <Badge tone="info">{row.module}</Badge>
              <span className="text-[var(--text-muted)]">
                {formatDateTime(row.created_at, language)}
              </span>
            </div>
            <p className="font-mono font-semibold">{row.action}</p>
            <p className="text-[var(--text-secondary)]">
              {row.full_name || row.username || "System"}
              {row.description ? ` — ${row.description}` : ""}
            </p>
          </div>
        )}
      />

      <PagePagination
        page={page}
        totalPages={totalPages}
        total={total}
        onPageChange={setPage}
      />
    </div>
  );
}
