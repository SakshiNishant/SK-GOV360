import { ArrowLeft, Link2, Save, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  adminApi,
  documentsApi,
  grievancesApi,
  officeTasksApi,
  type DocumentItem,
  type Grievance,
  type OfficeTask,
  type OfficeTaskAssignmentHistory,
  type OfficeTaskDocument,
  type OfficeTaskFollowUp,
  type OfficeTaskHistory,
  type OfficeTaskStatus,
  type PriorityLevel,
  type UserRecord,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Button,
  Card,
  CardBody,
  CardHeader,
  ErrorState,
  InputField,
  LoadingState,
  PageHeader,
  PriorityBadge,
  SelectField,
  StatusBadge,
  TextareaField,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime } from "../utils/format";

const ALLOWED_TRANSITIONS: Record<OfficeTaskStatus, OfficeTaskStatus[]> = {
  open: ["in_progress", "cancelled"],
  in_progress: ["blocked", "completed", "cancelled"],
  blocked: ["in_progress", "completed", "cancelled"],
  completed: ["closed"],
  closed: [],
  cancelled: [],
};

function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const offsetMs = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
}

export function OfficeTaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();

  const canManage = hasPermission("office_tasks.manage");
  const canViewDocs = hasPermission("documents.view");
  const canViewGrievances = hasPermission("grievances.view");

  const [task, setTask] = useState<OfficeTask | null>(null);
  const [history, setHistory] = useState<OfficeTaskHistory[]>([]);
  const [assignmentHistory, setAssignmentHistory] = useState<OfficeTaskAssignmentHistory[]>([]);
  const [attachments, setAttachments] = useState<OfficeTaskDocument[]>([]);
  const [docsError, setDocsError] = useState<string | null>(null);

  const [users, setUsers] = useState<UserRecord[]>([]);
  const [availableDocs, setAvailableDocs] = useState<DocumentItem[]>([]);
  const [docIdInput, setDocIdInput] = useState("");
  const [grievanceLinks, setGrievanceLinks] = useState<{ id: string; grievance_id: string; created_at: string }[]>([]);
  const [availableGrievances, setAvailableGrievances] = useState<Grievance[]>([]);
  const [grievanceIdInput, setGrievanceIdInput] = useState("");
  const [grievanceError, setGrievanceError] = useState<string | null>(null);
  const [followUps, setFollowUps] = useState<OfficeTaskFollowUp[]>([]);
  const [followUpDueAt, setFollowUpDueAt] = useState("");
  const [followUpAssigneeId, setFollowUpAssigneeId] = useState("");
  const [followUpError, setFollowUpError] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  // Edit form
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<PriorityLevel>("normal");
  const [nextStatus, setNextStatus] = useState<string>("");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    setDocsError(null);
    setGrievanceError(null);
    setFollowUpError(null);
    try {
      const [taskRes, histRes, assignRes] = await Promise.all([
        officeTasksApi.get(id),
        officeTasksApi.history(id),
        officeTasksApi.assignmentHistory(id),
      ]);
      setTask(taskRes);
      setHistory(histRes);
      setAssignmentHistory(assignRes);
      try {
        setFollowUps(await officeTasksApi.listFollowUps(id));
      } catch (err) {
        setFollowUps([]);
        setFollowUpError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }

      setTitle(taskRes.title);
      setDescription(taskRes.description ?? "");
      setPriority(taskRes.priority);
      setNextStatus("");
      setAssigneeId(taskRes.assigned_to_id ?? "");
      setDueAt(toDatetimeLocalValue(taskRes.due_at));

      if (canViewDocs) {
        try {
          const docs = await officeTasksApi.listDocuments(id);
          setAttachments(docs);
        } catch (err) {
          setDocsError(err instanceof ApiError ? err.detail : t.common.errorTitle);
        }
      }
      if (canViewGrievances) {
        try {
          const [links, cases] = await Promise.all([
            officeTasksApi.listGrievances(id),
            grievancesApi.list({ constituency_id: taskRes.constituency_id, limit: 100 }),
          ]);
          setGrievanceLinks(links);
          setAvailableGrievances(cases.filter((item) =>
            item.area_id === taskRes.area_id && item.department_id === taskRes.department_id,
          ));
        } catch (err) {
          setGrievanceError(err instanceof ApiError ? err.detail : t.common.errorTitle);
        }
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [id, canViewDocs, canViewGrievances, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (hasPermission("users.view")) {
      adminApi.listUsers().then(setUsers).catch(() => {});
    }
    if (canViewDocs) {
      documentsApi.list(0, 100).then((r) => setAvailableDocs(r.items)).catch(() => {});
    }
  }, [hasPermission, canViewDocs]);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !task) return;
    setSaveError(null);
    setSaveSuccess(false);
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        title: title.trim(),
        description: description.trim() || null,
        priority,
        assigned_to_id: assigneeId || null,
        due_at: dueAt ? new Date(dueAt).toISOString() : null,
      };
      if (nextStatus && nextStatus !== task.status) {
        payload.status = nextStatus;
      }
      await officeTasksApi.update(id, payload);
      setSaveSuccess(true);
      await load();
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const handleAttachDoc = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !docIdInput.trim()) return;
    setDocsError(null);
    try {
      await officeTasksApi.attachDocument(id, docIdInput.trim());
      setDocIdInput("");
      await load();
    } catch (err) {
      setDocsError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleDetachDoc = async (documentId: string) => {
    if (!id) return;
    setDocsError(null);
    try {
      await officeTasksApi.detachDocument(id, documentId);
      await load();
    } catch (err) {
      setDocsError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleLinkGrievance = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !grievanceIdInput) return;
    setGrievanceError(null);
    try {
      await officeTasksApi.linkGrievance(id, grievanceIdInput);
      setGrievanceIdInput("");
      await load();
    } catch (err) {
      setGrievanceError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleUnlinkGrievance = async (grievanceId: string) => {
    if (!id) return;
    setGrievanceError(null);
    try {
      await officeTasksApi.unlinkGrievance(id, grievanceId);
      await load();
    } catch (err) {
      setGrievanceError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleCreateFollowUp = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !followUpDueAt) return;
    setFollowUpError(null);
    try {
      await officeTasksApi.createFollowUp(id, {
        due_at: new Date(followUpDueAt).toISOString(),
        assigned_to_id: followUpAssigneeId || null,
      });
      setFollowUpDueAt("");
      setFollowUpAssigneeId("");
      await load();
    } catch (err) {
      setFollowUpError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleUpdateFollowUp = async (followUpId: string, status: "completed" | "cancelled") => {
    if (!id) return;
    setFollowUpError(null);
    try {
      await officeTasksApi.updateFollowUp(id, followUpId, status);
      await load();
    } catch (err) {
      setFollowUpError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  if (loading) return <LoadingState />;
  if (error || !task) {
    return (
      <ErrorState
        description={error?.message}
        isForbidden={error?.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  const validTransitions = ALLOWED_TRANSITIONS[task.status] ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        title={task.title}
        subtitle={`${t.common.createdAt}: ${formatDateTime(task.created_at, language)}`}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.officeTasks, to: "/office-tasks" },
          { label: task.title },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
            <Link to="/office-tasks">
              <Button variant="outline" size="sm" icon={<ArrowLeft className="h-3.5 w-3.5" />}>
                {t.common.back}
              </Button>
            </Link>
          </div>
        }
      />

      {canManage && (
        <Card>
          <CardHeader title={t.officeTasks.editTask} />
          <CardBody>
            <form onSubmit={handleSave} className="space-y-4">
              {saveError && <AlertBanner tone="danger">{saveError}</AlertBanner>}
              {saveSuccess && <AlertBanner tone="success">{t.common.save}</AlertBanner>}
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
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <SelectField
                  label={t.common.status}
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                >
                  <option value="">
                    {(t.statuses as Record<string, string>)[task.status] ?? task.status}
                  </option>
                  {validTransitions.map((st) => (
                    <option key={st} value={st}>
                      {(t.statuses as Record<string, string>)[st] ?? st}
                    </option>
                  ))}
                </SelectField>
                <SelectField
                  label={t.common.priority}
                  value={priority}
                  onChange={(e) => setPriority(e.target.value as PriorityLevel)}
                >
                  <option value="low">{t.priorities.low}</option>
                  <option value="normal">{t.priorities.normal}</option>
                  <option value="high">{t.priorities.high}</option>
                  <option value="urgent">{t.priorities.urgent}</option>
                </SelectField>
                <InputField
                  label={t.officeTasks.dueAt}
                  type="datetime-local"
                  value={dueAt}
                  onChange={(e) => setDueAt(e.target.value)}
                />
                {users.length > 0 ? (
                  <SelectField
                    label={t.officeTasks.assignedTo}
                    value={assigneeId}
                    onChange={(e) => setAssigneeId(e.target.value)}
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
                    value={assigneeId}
                    onChange={(e) => setAssigneeId(e.target.value)}
                  />
                )}
              </div>
              <div className="flex justify-end">
                <Button type="submit" loading={saving} icon={<Save className="h-3.5 w-3.5" />}>
                  {t.common.save}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title={t.officeTasks.followUps} />
        <CardBody className="space-y-4">
          {followUpError && <AlertBanner tone="warning">{followUpError}</AlertBanner>}
          {canManage && !["closed", "cancelled"].includes(task.status) && (
            <form onSubmit={handleCreateFollowUp} className="flex flex-wrap items-end gap-2">
              <div className="min-w-[220px] flex-1">
                <InputField
                  label={t.officeTasks.followUpDueAt}
                  type="datetime-local"
                  value={followUpDueAt}
                  onChange={(e) => setFollowUpDueAt(e.target.value)}
                  requiredMark
                />
              </div>
              {users.length > 0 && (
                <div className="min-w-[200px] flex-1">
                  <SelectField
                    label={t.officeTasks.followUpAssignee}
                    value={followUpAssigneeId}
                    onChange={(e) => setFollowUpAssigneeId(e.target.value)}
                  >
                    <option value="">{t.common.none}</option>
                    {users.filter((u) => u.is_active).map((u) => (
                      <option key={u.id} value={u.id}>{u.full_name}</option>
                    ))}
                  </SelectField>
                </div>
              )}
              <Button type="submit" size="sm" disabled={!followUpDueAt}>
                {t.officeTasks.newFollowUp}
              </Button>
            </form>
          )}
          {followUps.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
          ) : (
            <ul className="divide-y divide-[var(--border-subtle)] text-xs">
              {followUps.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div>
                    <p className="font-medium">{formatDateTime(item.due_at, language)}</p>
                    <p className="text-[var(--text-muted)]">
                      {(t.statuses as Record<string, string>)[item.status] ?? item.status}
                      {item.assigned_to_id ? ` · ${users.find((u) => u.id === item.assigned_to_id)?.full_name ?? item.assigned_to_id}` : ""}
                    </p>
                  </div>
                  {canManage && item.status === "open" && (
                    <div className="flex gap-2">
                      <Button variant="outline" size="sm" onClick={() => void handleUpdateFollowUp(item.id, "completed")}>
                        {t.officeTasks.completeFollowUp}
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => void handleUpdateFollowUp(item.id, "cancelled")}>
                        {t.officeTasks.cancelFollowUp}
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-[var(--text-muted)]">{t.officeTasks.followUpPolicyNote}</p>
        </CardBody>
      </Card>

      {/* Linked Documents */}
      {canViewDocs && (
        <Card>
          <CardHeader title={t.officeTasks.linkedDocuments} />
          <CardBody className="space-y-4">
            {docsError && <AlertBanner tone="warning">{docsError}</AlertBanner>}

            {canManage && (
              <form onSubmit={handleAttachDoc} className="flex flex-wrap items-end gap-2">
                <div className="min-w-[240px] flex-1">
                  {availableDocs.length > 0 ? (
                    <SelectField
                      label={t.officeTasks.attachDocument}
                      value={docIdInput}
                      onChange={(e) => setDocIdInput(e.target.value)}
                    >
                      <option value="">{t.common.selectOption}</option>
                      {availableDocs
                        .filter((d) => d.status === "active")
                        .map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.title} ({d.id.slice(0, 8)}…)
                          </option>
                        ))}
                    </SelectField>
                  ) : (
                    <InputField
                      label={t.officeTasks.attachDocument}
                      placeholder={t.officeTasks.documentIdPlaceholder}
                      value={docIdInput}
                      onChange={(e) => setDocIdInput(e.target.value)}
                    />
                  )}
                </div>
                <Button type="submit" size="sm" icon={<Link2 className="h-3.5 w-3.5" />}>
                  {t.officeTasks.attachDocument}
                </Button>
              </form>
            )}

            {attachments.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)] text-xs">
                {attachments.map((att) => (
                  <li key={att.id} className="flex items-center justify-between gap-2 py-2.5">
                    <div>
                      <Link
                        to={`/documents/${att.document_id}`}
                        className="font-medium text-[var(--accent-primary)] hover:underline"
                      >
                        {availableDocs.find((d) => d.id === att.document_id)?.title ?? att.document_id}
                      </Link>
                      <p className="text-[var(--text-muted)]">
                        {formatDateTime(att.created_at, language)}
                      </p>
                    </div>
                    {canManage && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void handleDetachDoc(att.document_id)}
                        icon={<Trash2 className="h-3.5 w-3.5 text-red-500" />}
                      >
                        {t.officeTasks.detach}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      )}

      {canViewGrievances && (
        <Card>
          <CardHeader title={t.officeTasks.linkedGrievances} />
          <CardBody className="space-y-4">
            {grievanceError && <AlertBanner tone="warning">{grievanceError}</AlertBanner>}
            {canManage && availableGrievances.some((item) => !grievanceLinks.some((link) => link.grievance_id === item.id)) && (
              <form onSubmit={handleLinkGrievance} className="flex flex-wrap items-end gap-2">
                <div className="min-w-[240px] flex-1">
                  <SelectField
                    label={t.officeTasks.linkGrievance}
                    value={grievanceIdInput}
                    onChange={(e) => setGrievanceIdInput(e.target.value)}
                  >
                    <option value="">{t.common.selectOption}</option>
                    {availableGrievances
                      .filter((item) => !grievanceLinks.some((link) => link.grievance_id === item.id))
                      .map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.reference_code} · {(t.statuses as Record<string, string>)[item.status] ?? item.status}
                        </option>
                      ))}
                  </SelectField>
                </div>
                <Button type="submit" size="sm" disabled={!grievanceIdInput} icon={<Link2 className="h-3.5 w-3.5" />}>
                  {t.officeTasks.linkGrievance}
                </Button>
              </form>
            )}
            {grievanceLinks.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)] text-xs">
                {grievanceLinks.map((link) => {
                  const item = availableGrievances.find((candidate) => candidate.id === link.grievance_id);
                  return (
                    <li key={link.id} className="flex items-center justify-between gap-2 py-2.5">
                      <div>
                        <Link to={`/grievances/${link.grievance_id}`} className="font-medium text-[var(--accent-primary)] hover:underline">
                          {item?.reference_code ?? link.grievance_id}
                        </Link>
                        {item && <p className="text-[var(--text-muted)]">{(t.statuses as Record<string, string>)[item.status] ?? item.status}</p>}
                        <p className="text-[var(--text-muted)]">{formatDateTime(link.created_at, language)}</p>
                      </div>
                      {canManage && (
                        <Button variant="ghost" size="sm" onClick={() => void handleUnlinkGrievance(link.grievance_id)} icon={<Trash2 className="h-3.5 w-3.5 text-red-500" />}>
                          {t.officeTasks.detach}
                        </Button>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="text-xs text-[var(--text-muted)]">{t.officeTasks.grievanceLinkPrivacyNote}</p>
          </CardBody>
        </Card>
      )}

      {/* Histories */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={t.officeTasks.statusHistory} />
          <CardBody>
            {history.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="space-y-2.5 text-xs">
                {history.map((h) => (
                  <li key={h.id} className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2 last:border-none">
                    <div className="flex items-center gap-1.5">
                      {h.from_status ? <StatusBadge status={h.from_status} /> : <span>—</span>}
                      <span>→</span>
                      <StatusBadge status={h.to_status} />
                    </div>
                    <span className="text-[var(--text-muted)]">
                      {formatDateTime(h.created_at, language)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title={t.officeTasks.assignmentHistory} />
          <CardBody>
            {assignmentHistory.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="space-y-2.5 text-xs">
                {assignmentHistory.map((h) => (
                  <li key={h.id} className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2 last:border-none">
                    <span>
                      {(h.from_user_id && users.find((u) => u.id === h.from_user_id)?.full_name) ||
                        h.from_user_id ||
                        "—"}{" "}
                      →{" "}
                      {(h.to_user_id && users.find((u) => u.id === h.to_user_id)?.full_name) ||
                        h.to_user_id ||
                        "—"}
                    </span>
                    <span className="text-[var(--text-muted)]">
                      {formatDateTime(h.created_at, language)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
