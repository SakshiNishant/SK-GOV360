import { Eye, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  constituencyApi,
  departmentsApi,
  developmentWorksApi,
  type Area,
  type Constituency,
  type Department,
  type DepartmentOffice,
  type DevelopmentWork,
  type WorkStatus,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Button,
  DataTable,
  InputField,
  Modal,
  OffsetPagination,
  PageHeader,
  SelectField,
  StatusBadge,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatCurrencyINR, formatDate, localizedDepartmentName } from "../utils/format";

const WORK_STATUSES: WorkStatus[] = [
  "planned",
  "in_progress",
  "on_hold",
  "completed",
  "closed",
  "cancelled",
];

const LIMIT = 25;

export function DevelopmentWorksPage() {
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("development.manage");

  const [works, setWorks] = useState<DevelopmentWork[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [statusFilter, setStatusFilter] = useState<WorkStatus | "">("");
  const [financialYearFilter, setFinancialYearFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [delayedOnly, setDelayedOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  // Create modal
  const [modalOpen, setModalOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [locationDescription, setLocationDescription] = useState("");
  const [formConstId, setFormConstId] = useState("");
  const [formAreaId, setFormAreaId] = useState("");
  const [formAreas, setFormAreas] = useState<Area[]>([]);
  const [formDeptId, setFormDeptId] = useState("");
  const [formOfficeId, setFormOfficeId] = useState("");
  const [formOffices, setFormOffices] = useState<DepartmentOffice[]>([]);
  const [financialYear, setFinancialYear] = useState("");
  const [estimatedCost, setEstimatedCost] = useState("");
  const [approvedBudget, setApprovedBudget] = useState("");
  const [fundingSource, setFundingSource] = useState("");
  const [startDate, setStartDate] = useState("");
  const [expectedCompletionDate, setExpectedCompletionDate] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const fy = financialYearFilter.trim();
      const list = await developmentWorksApi.list({
        status: statusFilter,
        category: categoryFilter.trim() || undefined,
        financial_year: /^\d{4}-\d{2}$/.test(fy) ? fy : undefined,
        search: search.trim() || undefined,
        delayed: delayedOnly,
        limit: LIMIT,
        offset,
      });
      setWorks(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [statusFilter, categoryFilter, financialYearFilter, search, delayedOnly, offset, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (hasPermission("constituency.view")) {
      constituencyApi.list().then(setConstituencies).catch(() => {});
    }
    if (hasPermission("departments.view")) {
      departmentsApi.list(false).then(setDepartments).catch(() => {});
    }
  }, [hasPermission]);

  useEffect(() => {
    if (!formConstId) {
      setFormAreas([]);
      setFormOffices([]);
      return;
    }
    if (hasPermission("constituency.view")) {
      constituencyApi.listAreas(formConstId).then(setFormAreas).catch(() => setFormAreas([]));
    }
    if (hasPermission("departments.view")) {
      departmentsApi.listOffices(formConstId).then(setFormOffices).catch(() => setFormOffices([]));
    }
  }, [formConstId, hasPermission]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!title.trim() || !category.trim() || !formConstId) {
      setFormError(t.common.invalidForm);
      return;
    }
    if (formOfficeId && !formDeptId) {
      setFormError(t.officeTasks.officeRequiresDept);
      return;
    }
    if (financialYear.trim() && !/^\d{4}-\d{2}$/.test(financialYear.trim())) {
      setFormError(t.developmentWorks.financialYearHint);
      return;
    }
    if (startDate && expectedCompletionDate && expectedCompletionDate < startDate) {
      setFormError(t.common.invalidForm);
      return;
    }

    setSaving(true);
    try {
      await developmentWorksApi.create({
        title: title.trim(),
        category: category.trim(),
        description: description.trim() || null,
        location_description: locationDescription.trim() || null,
        constituency_id: formConstId,
        area_id: formAreaId || null,
        department_id: formDeptId || null,
        office_id: formOfficeId || null,
        financial_year: financialYear.trim() || null,
        estimated_cost: estimatedCost.trim() || null,
        approved_budget: approvedBudget.trim() || null,
        funding_source: fundingSource.trim() || null,
        start_date: startDate || null,
        expected_completion_date: expectedCompletionDate || null,
      });
      setModalOpen(false);
      setOffset(0);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const columns: ColumnDef<DevelopmentWork>[] = [
    {
      key: "title",
      header: t.developmentWorks.workTitle,
      render: (row) => (
        <div className="space-y-0.5">
          <Link
            to={`/development-works/${row.id}`}
            className="font-semibold text-[var(--accent-primary)] hover:underline"
          >
            {row.title}
          </Link>
          <p className="text-xs text-[var(--text-muted)]">
            {row.category} • {row.district}, {row.state}
            {row.financial_year ? ` • FY ${row.financial_year}` : ""}
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "progress",
      header: t.developmentWorks.progressPercent,
      render: (row) => (
        <div className="w-28 space-y-1">
          <div className="flex justify-between text-xs">
            <span className="font-medium">{row.progress_percent}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
            <div
              className="h-full rounded-full bg-[var(--accent-primary)]"
              style={{ width: `${row.progress_percent}%` }}
            />
          </div>
        </div>
      ),
    },
    {
      key: "budget",
      header: t.developmentWorks.approvedBudget,
      render: (row) => (
        <span className="text-xs font-medium">
          {formatCurrencyINR(row.approved_budget ?? row.estimated_cost, language)}
        </span>
      ),
    },
    {
      key: "expected",
      header: t.developmentWorks.expectedCompletionDate,
      render: (row) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {formatDate(row.expected_completion_date, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => (
        <Link to={`/development-works/${row.id}`}>
          <Button variant="ghost" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>
            {t.common.viewDetails}
          </Button>
        </Link>
      ),
    },
  ];

  const availableOffices = formOffices.filter((o) => !formDeptId || o.department_id === formDeptId);

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.developmentWorks.title}
        subtitle={t.developmentWorks.subtitle}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.developmentWorks },
        ]}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              {t.common.refresh}
            </Button>
            {canManage && (
              <Button
                size="sm"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => {
                  setTitle("");
                  setCategory("");
                  setDescription("");
                  setLocationDescription("");
                  setFormConstId(constituencies[0]?.id ?? "");
                  setFormAreaId("");
                  setFormDeptId("");
                  setFormOfficeId("");
                  setFinancialYear("");
                  setEstimatedCost("");
                  setApprovedBudget("");
                  setFundingSource("");
                  setStartDate("");
                  setExpectedCompletionDate("");
                  setFormError(null);
                  setModalOpen(true);
                }}
              >
                {t.developmentWorks.newWork}
              </Button>
            )}
          </>
        }
      />

      <AlertBanner tone="info">{t.developmentWorks.pendingApprovalsNote}</AlertBanner>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <InputField
          label={t.common.search}
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setOffset(0);
          }}
        />
        <SelectField
          label={t.common.status}
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as WorkStatus | "");
            setOffset(0);
          }}
        >
          <option value="">{t.common.all}</option>
          {WORK_STATUSES.map((st) => (
            <option key={st} value={st}>
              {(t.statuses as Record<string, string>)[st] ?? st}
            </option>
          ))}
        </SelectField>
        <InputField
          label={t.developmentWorks.category}
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setOffset(0);
          }}
        />
        <InputField
          label={t.developmentWorks.financialYear}
          placeholder="2026-27"
          value={financialYearFilter}
          onChange={(e) => {
            setFinancialYearFilter(e.target.value);
            setOffset(0);
          }}
        />
        <div className="flex items-end">
          <label className="flex h-[38px] w-full items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-secondary)] cursor-pointer">
            <input
              type="checkbox"
              checked={delayedOnly}
              onChange={(e) => {
                setDelayedOnly(e.target.checked);
                setOffset(0);
              }}
            />
            <span>{t.developmentWorks.delayedOnly}</span>
          </label>
        </div>
      </div>

      <DataTable
        columns={columns}
        rows={works}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Link
                  to={`/development-works/${row.id}`}
                  className="font-semibold text-[var(--accent-primary)] hover:underline"
                >
                  {row.title}
                </Link>
                <p className="text-xs text-[var(--text-muted)]">{row.category}</p>
              </div>
              <StatusBadge status={row.status} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>{row.progress_percent}%</span>
              <span className="font-medium">
                {formatCurrencyINR(row.approved_budget ?? row.estimated_cost, language)}
              </span>
            </div>
            <Link to={`/development-works/${row.id}`} className="block pt-1">
              <Button variant="outline" size="sm" className="w-full">
                {t.common.viewDetails}
              </Button>
            </Link>
          </div>
        )}
      />

      <OffsetPagination offset={offset} limit={LIMIT} itemCount={works.length} onChange={setOffset} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={t.developmentWorks.newWork}
        size="lg"
      >
        <form onSubmit={handleCreate} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.developmentWorks.workTitle}
              requiredMark
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={250}
            />
            <InputField
              label={t.developmentWorks.category}
              requiredMark
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              maxLength={80}
            />
          </div>

          <TextareaField
            label={t.common.description}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          <InputField
            label={t.developmentWorks.locationDesc}
            value={locationDescription}
            onChange={(e) => setLocationDescription(e.target.value)}
            maxLength={500}
          />

          <div className="grid gap-3 sm:grid-cols-2">
            {constituencies.length > 0 ? (
              <SelectField
                label={t.nav.constituency}
                requiredMark
                value={formConstId}
                onChange={(e) => {
                  setFormConstId(e.target.value);
                  setFormAreaId("");
                  setFormOfficeId("");
                }}
              >
                <option value="">{t.common.selectOption}</option>
                {constituencies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </SelectField>
            ) : (
              <InputField
                label={`${t.nav.constituency} UUID`}
                requiredMark
                value={formConstId}
                onChange={(e) => setFormConstId(e.target.value)}
              />
            )}

            <SelectField
              label={t.departments.area}
              value={formAreaId}
              onChange={(e) => setFormAreaId(e.target.value)}
            >
              <option value="">{t.common.none}</option>
              {formAreas.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </SelectField>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <SelectField
              label={t.nav.departments}
              value={formDeptId}
              onChange={(e) => {
                setFormDeptId(e.target.value);
                setFormOfficeId("");
              }}
            >
              <option value="">{t.common.none}</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {localizedDepartmentName(d, language)}
                </option>
              ))}
            </SelectField>

            <SelectField
              label={t.officeTasks.office}
              value={formOfficeId}
              disabled={!formDeptId}
              onChange={(e) => setFormOfficeId(e.target.value)}
            >
              <option value="">{t.common.none}</option>
              {availableOffices.map((o) => (
                <option key={o.id} value={o.id}>
                  {localizedDepartmentName(o, language)}
                </option>
              ))}
            </SelectField>
          </div>

          <div className="grid gap-3 sm:grid-cols-4">
            <InputField
              label={t.developmentWorks.financialYear}
              hint={t.developmentWorks.financialYearHint}
              placeholder="2026-27"
              value={financialYear}
              onChange={(e) => setFinancialYear(e.target.value)}
            />
            <InputField
              label={t.developmentWorks.estimatedCost}
              type="number"
              min="0"
              step="0.01"
              value={estimatedCost}
              onChange={(e) => setEstimatedCost(e.target.value)}
            />
            <InputField
              label={t.developmentWorks.approvedBudget}
              type="number"
              min="0"
              step="0.01"
              value={approvedBudget}
              onChange={(e) => setApprovedBudget(e.target.value)}
            />
            <InputField
              label={t.developmentWorks.fundingSource}
              value={fundingSource}
              onChange={(e) => setFundingSource(e.target.value)}
              maxLength={200}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.developmentWorks.startDate}
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <InputField
              label={t.developmentWorks.expectedCompletionDate}
              type="date"
              value={expectedCompletionDate}
              onChange={(e) => setExpectedCompletionDate(e.target.value)}
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
