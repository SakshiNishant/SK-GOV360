import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useI18n } from "../../i18n";
import { Button } from "./Button";
import { EmptyState, ErrorState, LoadingState } from "./Feedback";

export interface ColumnDef<T> {
  key: string;
  header: string;
  className?: string;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  loading = false,
  error = null,
  onRetry,
  emptyTitle,
  emptyDescription,
  renderMobileCard,
  onRowClick,
}: {
  columns: ColumnDef<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  loading?: boolean;
  error?: { message: string; isForbidden?: boolean } | null;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyDescription?: string;
  renderMobileCard?: (row: T) => ReactNode;
  onRowClick?: (row: T) => void;
}) {
  if (loading) return <LoadingState />;
  if (error) {
    return (
      <ErrorState
        description={error.message}
        isForbidden={error.isForbidden}
        onRetry={onRetry}
      />
    );
  }
  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  return (
    <div className="space-y-3">
      {renderMobileCard && (
        <div className="grid gap-3 md:hidden">
          {rows.map((row) => (
            <div
              key={rowKey(row)}
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 shadow-xs"
            >
              {renderMobileCard(row)}
            </div>
          ))}
        </div>
      )}

      <div
        className={`${
          renderMobileCard ? "hidden md:block" : "block"
        } overflow-x-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-xs`}
      >
        <table className="w-full min-w-[640px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70">
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`px-4 py-3 text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)] ${col.className ?? ""}`}
                >
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]">
            {rows.map((row) => (
              <tr
                key={rowKey(row)}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={`transition-colors hover:bg-[var(--bg-subtle)]/50 ${
                  onRowClick ? "cursor-pointer" : ""
                }`}
              >
                {columns.map((col) => (
                  <td key={col.key} className={`px-4 py-3 align-top text-[var(--text-primary)] ${col.className ?? ""}`}>
                    {col.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function OffsetPagination({
  offset,
  limit,
  itemCount,
  onChange,
}: {
  offset: number;
  limit: number;
  itemCount: number;
  onChange: (nextOffset: number) => void;
}) {
  const { t, formatMessage } = useI18n();
  const hasPrev = offset > 0;
  const hasNext = itemCount >= limit;
  const currentPage = Math.floor(offset / limit) + 1;

  if (!hasPrev && !hasNext) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 text-xs text-[var(--text-muted)]">
      <span>{formatMessage(t.common.showingItems, { count: itemCount })}</span>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={!hasPrev}
          onClick={() => onChange(Math.max(0, offset - limit))}
          icon={<ChevronLeft className="h-3.5 w-3.5" />}
        >
          {t.common.previous}
        </Button>
        <span className="px-2 font-medium text-[var(--text-secondary)]">#{currentPage}</span>
        <Button
          variant="outline"
          size="sm"
          disabled={!hasNext}
          onClick={() => onChange(offset + limit)}
        >
          {t.common.next}
          <ChevronRight className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}

export function PagePagination({
  page,
  totalPages,
  total,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  onPageChange: (nextPage: number) => void;
}) {
  const { t, formatMessage } = useI18n();
  const safeTotalPages = Math.max(1, totalPages);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 text-xs text-[var(--text-muted)]">
      <span>{formatMessage(t.common.showingItems, { count: total })}</span>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          icon={<ChevronLeft className="h-3.5 w-3.5" />}
        >
          {t.common.previous}
        </Button>
        <span className="px-2 font-medium text-[var(--text-secondary)]">
          {formatMessage(t.common.pageOf, { page, total: safeTotalPages })}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={page >= safeTotalPages}
          onClick={() => onPageChange(page + 1)}
        >
          {t.common.next}
          <ChevronRight className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}
