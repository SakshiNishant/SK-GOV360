import { ArrowLeft, Link2, Plus, Save, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  developmentWorksApi,
  documentsApi,
  officeTasksApi,
  type DevelopmentWork,
  type DocumentItem,
  type MilestoneStatus,
  type OfficeTask,
  type WorkDocumentLink,
  type WorkMilestone,
  type WorkProgressHistory,
  type WorkStatus,
  type WorkStatusHistory,
  type WorkTaskLink,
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
  Modal,
  PageHeader,
  SelectField,
  StatusBadge,
  TextareaField,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatCurrencyINR, formatDate, formatDateTime } from "../utils/format";

const WORK_TRANSITIONS: Record<WorkStatus, WorkStatus[]> = {
  planned: ["in_progress", "cancelled"],
  in_progress: ["on_hold", "completed", "cancelled"],
  on_hold: ["in_progress", "completed", "cancelled"],
  completed: ["closed"],
  closed: [],
  cancelled: [],
};

const MILESTONE_TRANSITIONS: Record<MilestoneStatus, MilestoneStatus[]> = {
  pending: ["in_progress", "skipped"],
  in_progress: ["completed", "skipped"],
  completed: [],
  skipped: [],
};

export function DevelopmentWorkDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();

  const canManage = hasPermission("development.manage");
  const canViewDocs = hasPermission("documents.view");
  const canViewTasks = hasPermission("office_tasks.view");

  const [work, setWork] = useState<DevelopmentWork | null>(null);
  const [milestones, setMilestones] = useState<WorkMilestone[]>([]);
  const [statusHistory, setStatusHistory] = useState<WorkStatusHistory[]>([]);
  const [progressHistory, setProgressHistory] = useState<WorkProgressHistory[]>([]);
  const [docLinks, setDocLinks] = useState<WorkDocumentLink[]>([]);
  const [taskLinks, setTaskLinks] = useState<WorkTaskLink[]>([]);

  const [availableDocs, setAvailableDocs] = useState<DocumentItem[]>([]);
  const [availableTasks, setAvailableTasks] = useState<OfficeTask[]>([]);
  const [docIdInput, setDocIdInput] = useState("");
  const [taskIdInput, setTaskIdInput] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  // Edit form
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [nextStatus, setNextStatus] = useState<string>("");
  const [progressPercent, setProgressPercent] = useState<number>(0);
  const [actualCompletionDate, setActualCompletionDate] = useState("");
  const [approvedBudget, setApprovedBudget] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);

  // Milestone modal
  const [msOpen, setMsOpen] = useState(false);
  const [msTitle, setMsTitle] = useState("");
  const [msDesc, setMsDesc] = useState("");
  const [msDue, setMsDue] = useState("");
  const [msError, setMsError] = useState<string | null>(null);
  const [msSaving, setMsSaving] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    setLinkError(null);
    try {
      const [w, ms, sh, ph] = await Promise.all([
        developmentWorksApi.get(id),
        developmentWorksApi.listMilestones(id),
        developmentWorksApi.statusHistory(id),
        developmentWorksApi.progressHistory(id),
      ]);
      setWork(w);
      setMilestones(ms);
      setStatusHistory(sh);
      setProgressHistory(ph);

      setTitle(w.title);
      setCategory(w.category);
      setDescription(w.description ?? "");
      setNextStatus("");
      setProgressPercent(w.progress_percent);
      setActualCompletionDate(w.actual_completion_date ?? "");
      setApprovedBudget(w.approved_budget ?? "");

      if (canViewDocs) {
        developmentWorksApi
          .listDocuments(id)
          .then(setDocLinks)
          .catch((err) => setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle));
      }
      if (canViewTasks) {
        developmentWorksApi
          .listTasks(id)
          .then(setTaskLinks)
          .catch((err) => setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle));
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
  }, [id, canViewDocs, canViewTasks, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (canViewDocs) {
      documentsApi.list(0, 100).then((r) => setAvailableDocs(r.items)).catch(() => {});
    }
    if (canViewTasks) {
      officeTasksApi.list({ limit: 100, offset: 0 }).then(setAvailableTasks).catch(() => {});
    }
  }, [canViewDocs, canViewTasks]);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !work) return;
    setSaveError(null);
    setSaveSuccess(false);

    const effectiveStatus = (nextStatus || work.status) as WorkStatus;
    if (
      ["completed", "closed"].includes(effectiveStatus) &&
      (progressPercent !== 100 || !actualCompletionDate)
    ) {
      setSaveError(t.developmentWorks.completionRuleHint);
      return;
    }

    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        title: title.trim(),
        category: category.trim(),
        description: description.trim() || null,
        progress_percent: progressPercent,
        approved_budget: approvedBudget.trim() || null,
      };
      if (nextStatus && nextStatus !== work.status) {
        payload.status = nextStatus;
      }
      if (["completed", "closed"].includes(effectiveStatus)) {
        payload.actual_completion_date = actualCompletionDate;
      }
      await developmentWorksApi.update(id, payload);
      setSaveSuccess(true);
      await load();
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const handleCreateMilestone = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setMsError(null);
    if (!msTitle.trim()) {
      setMsError(t.common.requiredField);
      return;
    }
    setMsSaving(true);
    try {
      await developmentWorksApi.createMilestone(id, {
        title: msTitle.trim(),
        description: msDesc.trim() || null,
        due_date: msDue || null,
      });
      setMsOpen(false);
      setMsTitle("");
      setMsDesc("");
      setMsDue("");
      await load();
    } catch (err) {
      setMsError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setMsSaving(false);
    }
  };

  const handleMilestoneTransition = async (milestoneId: string, status: MilestoneStatus) => {
    if (!id) return;
    try {
      await developmentWorksApi.updateMilestone(id, milestoneId, { status });
      await load();
    } catch (err) {
      setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  if (loading) return <LoadingState />;
  if (error || !work) {
    return (
      <ErrorState
        description={error?.message}
        isForbidden={error?.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  const validWorkTransitions = WORK_TRANSITIONS[work.status] ?? [];
  const effectiveStatus = (nextStatus || work.status) as WorkStatus;

  return (
    <div className="space-y-5">
      <PageHeader
        title={work.title}
        subtitle={`${work.category} • ${work.district}, ${work.state}`}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.developmentWorks, to: "/development-works" },
          { label: work.title },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge status={work.status} />
            <Link to="/development-works">
              <Button variant="outline" size="sm" icon={<ArrowLeft className="h-3.5 w-3.5" />}>
                {t.common.back}
              </Button>
            </Link>
          </div>
        }
      />

      {/* Key Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">{t.developmentWorks.progressPercent}</p>
            <p className="mt-1 text-2xl font-bold">{work.progress_percent}%</p>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
              <div
                className="h-full rounded-full bg-[var(--accent-primary)]"
                style={{ width: `${work.progress_percent}%` }}
              />
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">{t.developmentWorks.estimatedCost}</p>
            <p className="mt-1 text-lg font-bold">{formatCurrencyINR(work.estimated_cost, language)}</p>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">{t.developmentWorks.approvedBudget}</p>
            <p className="mt-1 text-lg font-bold">{formatCurrencyINR(work.approved_budget, language)}</p>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">
              {t.developmentWorks.expectedCompletionDate}
            </p>
            <p className="mt-1 text-lg font-bold">
              {formatDate(work.expected_completion_date, language)}
            </p>
          </CardBody>
        </Card>
      </div>

      {/* Update Form */}
      {canManage && (
        <Card>
          <CardHeader title={t.developmentWorks.editWork} />
          <CardBody>
            <form onSubmit={handleSave} className="space-y-4">
              {saveError && <AlertBanner tone="danger">{saveError}</AlertBanner>}
              {saveSuccess && <AlertBanner tone="success">{t.common.save}</AlertBanner>}

              <div className="grid gap-3 sm:grid-cols-2">
                <InputField
                  label={t.developmentWorks.workTitle}
                  requiredMark
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
                <InputField
                  label={t.developmentWorks.category}
                  requiredMark
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                />
              </div>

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
                    {(t.statuses as Record<string, string>)[work.status] ?? work.status}
                  </option>
                  {validWorkTransitions.map((st) => (
                    <option key={st} value={st}>
                      {(t.statuses as Record<string, string>)[st] ?? st}
                    </option>
                  ))}
                </SelectField>

                <InputField
                  label={t.developmentWorks.progressPercent}
                  type="number"
                  min={0}
                  max={100}
                  value={progressPercent}
                  onChange={(e) => setProgressPercent(Number(e.target.value))}
                />

                <InputField
                  label={t.developmentWorks.approvedBudget}
                  type="number"
                  min="0"
                  step="0.01"
                  value={approvedBudget}
                  onChange={(e) => setApprovedBudget(e.target.value)}
                />

                {["completed", "closed"].includes(effectiveStatus) && (
                  <InputField
                    label={t.developmentWorks.actualCompletionDate}
                    type="date"
                    requiredMark
                    value={actualCompletionDate}
                    onChange={(e) => setActualCompletionDate(e.target.value)}
                  />
                )}
              </div>

              <p className="text-xs text-[var(--text-muted)]">{t.developmentWorks.completionRuleHint}</p>

              <div className="flex justify-end">
                <Button type="submit" loading={saving} icon={<Save className="h-3.5 w-3.5" />}>
                  {t.common.save}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      {/* Milestones */}
      <Card>
        <CardHeader
          title={t.developmentWorks.milestones}
          action={
            canManage &&
            !["completed", "closed", "cancelled"].includes(work.status) && (
              <Button size="sm" onClick={() => setMsOpen(true)} icon={<Plus className="h-3.5 w-3.5" />}>
                {t.developmentWorks.addMilestone}
              </Button>
            )
          }
        />
        <CardBody>
          {milestones.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
          ) : (
            <ul className="divide-y divide-[var(--border-subtle)]">
              {milestones.map((ms) => {
                const options = MILESTONE_TRANSITIONS[ms.status] ?? [];
                return (
                  <li key={ms.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{ms.title}</span>
                        <StatusBadge status={ms.status} />
                      </div>
                      {ms.description && (
                        <p className="text-xs text-[var(--text-muted)]">{ms.description}</p>
                      )}
                      <p className="text-xs text-[var(--text-muted)]">
                        {t.developmentWorks.dueDate}: {formatDate(ms.due_date, language)}
                      </p>
                    </div>
                    {canManage && options.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {options.map((target) => (
                          <Button
                            key={target}
                            variant="outline"
                            size="sm"
                            onClick={() => void handleMilestoneTransition(ms.id, target)}
                          >
                            → {(t.statuses as Record<string, string>)[target] ?? target}
                          </Button>
                        ))}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </CardBody>
      </Card>

      {linkError && <AlertBanner tone="warning">{linkError}</AlertBanner>}

      {/* Linked Tasks & Documents */}
      <div className="grid gap-4 lg:grid-cols-2">
        {canViewTasks && (
          <Card>
            <CardHeader title={t.developmentWorks.linkedTasks} />
            <CardBody className="space-y-3">
              {canManage && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (!id || !taskIdInput.trim()) return;
                    setLinkError(null);
                    try {
                      await developmentWorksApi.linkTask(id, taskIdInput.trim());
                      setTaskIdInput("");
                      await load();
                    } catch (err) {
                      setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle);
                    }
                  }}
                  className="flex flex-wrap items-end gap-2"
                >
                  <div className="min-w-[200px] flex-1">
                    {availableTasks.length > 0 ? (
                      <SelectField
                        label={t.developmentWorks.linkTask}
                        value={taskIdInput}
                        onChange={(e) => setTaskIdInput(e.target.value)}
                      >
                        <option value="">{t.common.selectOption}</option>
                        {availableTasks.map((tk) => (
                          <option key={tk.id} value={tk.id}>
                            {tk.title} ({tk.id.slice(0, 8)}…)
                          </option>
                        ))}
                      </SelectField>
                    ) : (
                      <InputField
                        label={t.developmentWorks.linkTask}
                        placeholder={t.developmentWorks.taskIdPlaceholder}
                        value={taskIdInput}
                        onChange={(e) => setTaskIdInput(e.target.value)}
                      />
                    )}
                  </div>
                  <Button type="submit" size="sm" icon={<Link2 className="h-3.5 w-3.5" />}>
                    {t.developmentWorks.linkTask}
                  </Button>
                </form>
              )}

              {taskLinks.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
              ) : (
                <ul className="divide-y divide-[var(--border-subtle)] text-xs">
                  {taskLinks.map((lk) => (
                    <li key={lk.id} className="flex items-center justify-between py-2">
                      <Link
                        to={`/office-tasks/${lk.task_id}`}
                        className="font-medium text-[var(--accent-primary)] hover:underline"
                      >
                        {availableTasks.find((tk) => tk.id === lk.task_id)?.title ?? lk.task_id}
                      </Link>
                      {canManage && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={async () => {
                            if (!id) return;
                            try {
                              await developmentWorksApi.unlinkTask(id, lk.task_id);
                              await load();
                            } catch (err) {
                              setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle);
                            }
                          }}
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

        {canViewDocs && (
          <Card>
            <CardHeader title={t.developmentWorks.linkedDocuments} />
            <CardBody className="space-y-3">
              {canManage && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (!id || !docIdInput.trim()) return;
                    setLinkError(null);
                    try {
                      await developmentWorksApi.attachDocument(id, docIdInput.trim());
                      setDocIdInput("");
                      await load();
                    } catch (err) {
                      setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle);
                    }
                  }}
                  className="flex flex-wrap items-end gap-2"
                >
                  <div className="min-w-[200px] flex-1">
                    {availableDocs.length > 0 ? (
                      <SelectField
                        label={t.developmentWorks.attachDocument}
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
                        label={t.developmentWorks.attachDocument}
                        placeholder={t.officeTasks.documentIdPlaceholder}
                        value={docIdInput}
                        onChange={(e) => setDocIdInput(e.target.value)}
                      />
                    )}
                  </div>
                  <Button type="submit" size="sm" icon={<Link2 className="h-3.5 w-3.5" />}>
                    {t.developmentWorks.attachDocument}
                  </Button>
                </form>
              )}

              {docLinks.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
              ) : (
                <ul className="divide-y divide-[var(--border-subtle)] text-xs">
                  {docLinks.map((lk) => (
                    <li key={lk.id} className="flex items-center justify-between py-2">
                      <Link
                        to={`/documents/${lk.document_id}`}
                        className="font-medium text-[var(--accent-primary)] hover:underline"
                      >
                        {availableDocs.find((d) => d.id === lk.document_id)?.title ?? lk.document_id}
                      </Link>
                      {canManage && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={async () => {
                            if (!id) return;
                            try {
                              await developmentWorksApi.detachDocument(id, lk.document_id);
                              await load();
                            } catch (err) {
                              setLinkError(err instanceof ApiError ? err.detail : t.common.errorTitle);
                            }
                          }}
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
      </div>

      {/* Histories */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={t.developmentWorks.statusHistory} />
          <CardBody>
            {statusHistory.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {statusHistory.map((h) => (
                  <li key={h.id} className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2 last:border-none">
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
          <CardHeader title={t.developmentWorks.progressHistory} />
          <CardBody>
            {progressHistory.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.noData}</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {progressHistory.map((h) => (
                  <li key={h.id} className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2 last:border-none">
                    <span className="font-medium">
                      {h.from_progress}% → {h.to_progress}%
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

      {/* Milestone Modal */}
      <Modal open={msOpen} onClose={() => setMsOpen(false)} title={t.developmentWorks.addMilestone}>
        <form onSubmit={handleCreateMilestone} className="space-y-3.5">
          {msError && <AlertBanner tone="danger">{msError}</AlertBanner>}
          <InputField
            label={t.developmentWorks.milestoneTitle}
            requiredMark
            value={msTitle}
            onChange={(e) => setMsTitle(e.target.value)}
            maxLength={200}
          />
          <TextareaField
            label={t.common.description}
            value={msDesc}
            onChange={(e) => setMsDesc(e.target.value)}
          />
          <InputField
            label={t.developmentWorks.dueDate}
            type="date"
            value={msDue}
            onChange={(e) => setMsDue(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setMsOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={msSaving}>
              {t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
