import { Eye, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  adminApi,
  constituencyApi,
  departmentsApi,
  officeTasksApi,
  type Area,
  type Constituency,
  type Department,
  type DepartmentOffice,
  type OfficeTask,
  type OfficeTaskStatus,
  type PriorityLevel,
  type UserRecord,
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
  PriorityBadge,
  SelectField,
  StatusBadge,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime, localizedDepartmentName } from "../utils/format";

const TASK_STATUSES: OfficeTaskStatus[] = [
  "open",
  "in_progress",
  "blocked",
  "completed",
  "closed",
  "cancelled",
];

const LIMIT = 25;

export function OfficeTasksPage() {
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("office_tasks.manage");

  const [tasks, setTasks] = useState<OfficeTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [statusFilter, setStatusFilter] = useState<OfficeTaskStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<PriorityLevel | "">("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<UserRecord[]>([]);

  // Create modal
  const [modalOpen, setModalOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formConstId, setFormConstId] = useState("");
  const [formAreaId, setFormAreaId] = useState("");
  const [formAreas, setFormAreas] = useState<Area[]>([]);
  const [formDeptId, setFormDeptId] = useState("");
  const [formOfficeId, setFormOfficeId] = useState("");
  const [formOffices, setFormOffices] = useState<DepartmentOffice[]>([]);
  const [formAssigneeId, setFormAssigneeId] = useState("");
  const [formPriority, setFormPriority] = useState<PriorityLevel>("normal");
  const [formDueAt, setFormDueAt] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await officeTasksApi.list({
        status: statusFilter,
        priority: priorityFilter,
        search: search.trim() || undefined,
        overdue: overdueOnly,
        limit: LIMIT,
        offset,
      });
      setTasks(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [statusFilter, priorityFilter, search, overdueOnly, offset, t.common.errorTitle]);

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
    if (hasPermission("users.view")) {
      adminApi.listUsers().then(setUsers).catch(() => {});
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
    if (!title.trim() || !formConstId) {
      setFormError(t.common.invalidForm);
      return;
    }
    if (formOfficeId && !formDeptId) {
      setFormError(t.officeTasks.officeRequiresDept);
      return;
    }

    setSaving(true);
    try {
      await officeTasksApi.create({
        title: title.trim(),
        description: description.trim() || null,
        constituency_id: formConstId,
        area_id: formAreaId || null,
        department_id: formDeptId || null,
        office_id: formOfficeId || null,
        assigned_to_id: formAssigneeId || null,
        priority: formPriority,
        due_at: formDueAt ? new Date(formDueAt).toISOString() : null,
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

  const columns: ColumnDef<OfficeTask>[] = [
    {
      key: "title",
      header: t.officeTasks.taskTitle,
      render: (row) => (
        <div className="space-y-0.5">
          <Link
            to={`/office-tasks/${row.id}`}
            className="font-semibold text-[var(--accent-primary)] hover:underline"
          >
            {row.title}
          </Link>
          {row.description && (
            <p className="line-clamp-1 text-xs text-[var(--text-muted)]">{row.description}</p>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "priority",
      header: t.common.priority,
      render: (row) => <PriorityBadge priority={row.priority} />,
    },
    {
      key: "due",
      header: t.officeTasks.dueAt,
      render: (row) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {formatDateTime(row.due_at, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => (
        <Link to={`/office-tasks/${row.id}`}>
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
        title={t.officeTasks.title}
        subtitle={t.officeTasks.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.officeTasks }]}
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
                  setDescription("");
                  setFormConstId(constituencies[0]?.id ?? "");
                  setFormAreaId("");
                  setFormDeptId("");
                  setFormOfficeId("");
                  setFormAssigneeId("");
                  setFormPriority("normal");
                  setFormDueAt("");
                  setFormError(null);
                  setModalOpen(true);
                }}
              >
                {t.officeTasks.newTask}
              </Button>
            )}
          </>
        }
      />

      <AlertBanner tone="info">{t.officeTasks.commentsPendingNote}</AlertBanner>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <InputField
          label={t.common.search}
          placeholder={t.officeTasks.searchPlaceholder}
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
            setStatusFilter(e.target.value as OfficeTaskStatus | "");
            setOffset(0);
          }}
        >
          <option value="">{t.common.all}</option>
          {TASK_STATUSES.map((st) => (
            <option key={st} value={st}>
              {(t.statuses as Record<string, string>)[st] ?? st}
            </option>
          ))}
        </SelectField>
        <SelectField
          label={t.common.priority}
          value={priorityFilter}
          onChange={(e) => {
            setPriorityFilter(e.target.value as PriorityLevel | "");
            setOffset(0);
          }}
        >
          <option value="">{t.common.all}</option>
          <option value="low">{t.priorities.low}</option>
          <option value="normal">{t.priorities.normal}</option>
          <option value="high">{t.priorities.high}</option>
          <option value="urgent">{t.priorities.urgent}</option>
        </SelectField>
        <div className="flex items-end">
          <label className="flex h-[38px] w-full items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-secondary)] cursor-pointer">
            <input
              type="checkbox"
              checked={overdueOnly}
              onChange={(e) => {
                setOverdueOnly(e.target.checked);
                setOffset(0);
              }}
            />
            <span>{t.officeTasks.overdueOnly}</span>
          </label>
        </div>
      </div>

      <DataTable
        columns={columns}
        rows={tasks}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <Link
                to={`/office-tasks/${row.id}`}
                className="font-semibold text-[var(--accent-primary)] hover:underline"
              >
                {row.title}
              </Link>
              <StatusBadge status={row.status} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <PriorityBadge priority={row.priority} />
              <span className="text-[var(--text-muted)]">{formatDateTime(row.due_at, language)}</span>
            </div>
            <Link to={`/office-tasks/${row.id}`} className="block pt-1">
              <Button variant="outline" size="sm" className="w-full">
                {t.common.viewDetails}
              </Button>
            </Link>
          </div>
        )}
      />

      <OffsetPagination offset={offset} limit={LIMIT} itemCount={tasks.length} onChange={setOffset} />

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={t.officeTasks.newTask} size="lg">
        <form onSubmit={handleCreate} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}
          <InputField
            label={t.officeTasks.taskTitle}
            requiredMark
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={240}
          />
          <TextareaField
            label={t.common.description}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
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

          <div className="grid gap-3 sm:grid-cols-3">
            <SelectField
              label={t.common.priority}
              value={formPriority}
              onChange={(e) => setFormPriority(e.target.value as PriorityLevel)}
            >
              <option value="low">{t.priorities.low}</option>
              <option value="normal">{t.priorities.normal}</option>
              <option value="high">{t.priorities.high}</option>
              <option value="urgent">{t.priorities.urgent}</option>
            </SelectField>

            <InputField
              label={t.officeTasks.dueAt}
              type="datetime-local"
              value={formDueAt}
              onChange={(e) => setFormDueAt(e.target.value)}
            />

            {users.length > 0 ? (
              <SelectField
                label={t.officeTasks.assignedTo}
                value={formAssigneeId}
                onChange={(e) => setFormAssigneeId(e.target.value)}
              >
                <option value="">{t.common.none}</option>
                {users
                  .filter((u) => u.is_active)
                  .map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name}
                    </option>
                  ))}
              </SelectField>
            ) : (
              <InputField
                label={`${t.officeTasks.assignedTo} UUID`}
                value={formAssigneeId}
                onChange={(e) => setFormAssigneeId(e.target.value)}
              />
            )}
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
