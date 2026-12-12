import { ArrowLeft, Eye, EyeOff, Lock, Save } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  adminApi,
  departmentsApi,
  grievancesApi,
  type Department,
  type Grievance,
  type GrievanceContact,
  type GrievanceContent,
  type GrievanceStatus,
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
import { formatDateTime, localizedDepartmentName } from "../utils/format";

const ALLOWED_TRANSITIONS: Record<GrievanceStatus, Array<Exclude<GrievanceStatus, "submitted">>> = {
  submitted: ["triaged", "rejected"],
  triaged: ["in_progress", "waiting_on_department", "rejected"],
  in_progress: ["waiting_on_department", "resolved", "rejected"],
  waiting_on_department: ["in_progress", "resolved", "rejected"],
  resolved: ["closed", "in_progress"],
  closed: ["in_progress"],
  rejected: ["triaged"],
};

export function GrievanceDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();

  const canManage = hasPermission("grievances.manage");
  const canViewContact = hasPermission("grievances.view") && hasPermission("grievances.contact.view");
  const canViewContent = hasPermission("grievances.view") && hasPermission("grievances.content.view");

  const [item, setItem] = useState<Grievance | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<UserRecord[]>([]);

  // Sensitive panels (explicitly fetched on click, never persisted in storage)
  const [contact, setContact] = useState<GrievanceContact | null>(null);
  const [contactLoading, setContactLoading] = useState(false);
  const [contactError, setContactError] = useState<string | null>(null);

  const [content, setContent] = useState<GrievanceContent | null>(null);
  const [contentLoading, setContentLoading] = useState(false);
  const [contentError, setContentError] = useState<string | null>(null);

  // Workflow update
  const [nextStatus, setNextStatus] = useState<string>("");
  const [nextPriority, setNextPriority] = useState<PriorityLevel>("normal");
  const [nextDeptId, setNextDeptId] = useState<string>("");
  const [nextAssigneeId, setNextAssigneeId] = useState<string>("");
  const [resolutionSummary, setResolutionSummary] = useState<string>("");
  const [updateError, setUpdateError] = useState<string | null>(null);
  const [updateSuccess, setUpdateSuccess] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const data = await grievancesApi.get(id);
      setItem(data);
      setNextStatus("");
      setNextPriority(data.priority);
      setNextDeptId(data.department_id ?? "");
      setNextAssigneeId(data.assigned_to_id ?? "");
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [id, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (hasPermission("departments.view")) {
      departmentsApi.list(false).then(setDepartments).catch(() => {});
    }
    if (hasPermission("users.view")) {
      adminApi.listUsers().then(setUsers).catch(() => {});
    }
  }, [hasPermission]);

  const revealContact = async () => {
    if (!id) return;
    setContactLoading(true);
    setContactError(null);
    try {
      const data = await grievancesApi.getContact(id);
      setContact(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setContactError(t.grievances.cryptoUnavailable);
      } else {
        setContactError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }
    } finally {
      setContactLoading(false);
    }
  };

  const revealContent = async () => {
    if (!id) return;
    setContentLoading(true);
    setContentError(null);
    try {
      const data = await grievancesApi.getContent(id);
      setContent(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setContentError(t.grievances.cryptoUnavailable);
      } else {
        setContentError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }
    } finally {
      setContentLoading(false);
    }
  };

  const handleUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !item) return;
    setUpdateError(null);
    setUpdateSuccess(false);

    const payload: Record<string, unknown> = {};
    if (nextStatus && nextStatus !== item.status) {
      payload.status = nextStatus;
    }
    if (nextPriority !== item.priority) {
      payload.priority = nextPriority;
    }
    if ((nextDeptId || null) !== item.department_id) {
      payload.department_id = nextDeptId || null;
    }
    if ((nextAssigneeId || null) !== item.assigned_to_id) {
      payload.assigned_to_id = nextAssigneeId || null;
    }
    const effectiveStatus = (nextStatus || item.status) as GrievanceStatus;
    if (effectiveStatus === "resolved" && resolutionSummary.trim()) {
      payload.resolution_summary = resolutionSummary.trim();
    }

    if (Object.keys(payload).length === 0) {
      setUpdateError(t.common.invalidForm);
      return;
    }

    setSaving(true);
    try {
      const updated = await grievancesApi.update(id, payload);
      setItem(updated);
      setNextStatus("");
      setResolutionSummary("");
      setUpdateSuccess(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setUpdateError(t.grievances.cryptoUnavailable);
      } else {
        setUpdateError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState />;
  if (error || !item) {
    return (
      <ErrorState
        description={error?.message}
        isForbidden={error?.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  const validTransitions = ALLOWED_TRANSITIONS[item.status] ?? [];
  const effectiveStatus = (nextStatus || item.status) as GrievanceStatus;

  return (
    <div className="space-y-5">
      <PageHeader
        title={item.reference_code}
        subtitle={`${item.category} • ${formatDateTime(item.created_at, language)}`}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.grievances, to: "/grievances" },
          { label: item.reference_code },
        ]}
        actions={
          <Link to="/grievances">
            <Button variant="outline" size="sm" icon={<ArrowLeft className="h-3.5 w-3.5" />}>
              {t.common.back}
            </Button>
          </Link>
        }
      />

      {/* Metadata Card */}
      <Card>
        <CardHeader
          title={t.grievances.metadataSection}
          action={
            <div className="flex items-center gap-2">
              <StatusBadge status={item.status} />
              <PriorityBadge priority={item.priority} />
            </div>
          }
        />
        <CardBody className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.grievances.category}</p>
            <p className="font-medium">{item.category}</p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.grievances.channel}</p>
            <p className="font-medium">
              {(t.grievances.channels as Record<string, string>)[item.channel] ?? item.channel}
            </p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.common.languageLabel}</p>
            <p className="font-medium">{item.language.toUpperCase()}</p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.grievances.department}</p>
            <p className="font-medium">
              {item.department_id
                ? (departments.find((d) => d.id === item.department_id)
                    ? localizedDepartmentName(
                        departments.find((d) => d.id === item.department_id)!,
                        language,
                      )
                    : item.department_id)
                : "—"}
            </p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.grievances.assignedUser}</p>
            <p className="font-medium">
              {item.assigned_to_id
                ? users.find((u) => u.id === item.assigned_to_id)?.full_name ?? item.assigned_to_id
                : "—"}
            </p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.grievances.resolvedAt}</p>
            <p className="font-medium">{formatDateTime(item.resolved_at, language)}</p>
          </div>
        </CardBody>
      </Card>

      {/* Sensitive Contact & Content Cards */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title={t.grievances.sensitiveContactTitle}
            action={
              canViewContact &&
              (contact ? (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setContact(null)}
                  icon={<EyeOff className="h-3.5 w-3.5" />}
                >
                  {t.grievances.hideSensitive}
                </Button>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  loading={contactLoading}
                  onClick={() => void revealContact()}
                  icon={<Eye className="h-3.5 w-3.5" />}
                >
                  {t.grievances.revealContact}
                </Button>
              ))
            }
          />
          <CardBody>
            {!canViewContact ? (
              <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                <Lock className="h-4 w-4 shrink-0 text-amber-600" />
                <span>{t.grievances.sensitivePermissionMissing} (grievances.contact.view)</span>
              </div>
            ) : contactError ? (
              <AlertBanner tone="warning">{contactError}</AlertBanner>
            ) : contact ? (
              <dl className="space-y-2 text-sm">
                <div>
                  <dt className="text-xs text-[var(--text-muted)]">{t.grievances.citizenName}</dt>
                  <dd className="font-semibold">{contact.citizen_name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-[var(--text-muted)]">{t.grievances.citizenMobile}</dt>
                  <dd className="font-mono text-xs">{contact.citizen_mobile || "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-[var(--text-muted)]">{t.grievances.citizenEmail}</dt>
                  <dd>{contact.citizen_email || "—"}</dd>
                </div>
              </dl>
            ) : (
              <p className="text-xs text-[var(--text-muted)]">
                {t.grievances.revealContact}
              </p>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title={t.grievances.sensitiveContentTitle}
            action={
              canViewContent &&
              (content ? (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setContent(null)}
                  icon={<EyeOff className="h-3.5 w-3.5" />}
                >
                  {t.grievances.hideSensitive}
                </Button>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  loading={contentLoading}
                  onClick={() => void revealContent()}
                  icon={<Eye className="h-3.5 w-3.5" />}
                >
                  {t.grievances.revealContent}
                </Button>
              ))
            }
          />
          <CardBody>
            {!canViewContent ? (
              <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                <Lock className="h-4 w-4 shrink-0 text-amber-600" />
                <span>{t.grievances.sensitivePermissionMissing} (grievances.content.view)</span>
              </div>
            ) : contentError ? (
              <AlertBanner tone="warning">{contentError}</AlertBanner>
            ) : content ? (
              <div className="space-y-3 text-sm">
                <div>
                  <p className="text-xs text-[var(--text-muted)]">{t.grievances.subject}</p>
                  <p className="font-semibold">{content.subject}</p>
                </div>
                <div>
                  <p className="text-xs text-[var(--text-muted)]">{t.grievances.narrative}</p>
                  <p className="whitespace-pre-wrap text-[var(--text-secondary)]">
                    {content.description}
                  </p>
                </div>
                {content.resolution_summary && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 dark:border-emerald-900/60 dark:bg-emerald-950/30">
                    <p className="text-xs font-semibold text-emerald-800 dark:text-emerald-300">
                      {t.grievances.resolutionSummary}
                    </p>
                    <p className="mt-1 whitespace-pre-wrap text-xs">{content.resolution_summary}</p>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-[var(--text-muted)]">{t.grievances.revealContent}</p>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Workflow Update Form */}
      {canManage && (
        <Card>
          <CardHeader title={t.grievances.updateWorkflow} />
          <CardBody>
            <form onSubmit={handleUpdate} className="space-y-4">
              {updateError && <AlertBanner tone="danger">{updateError}</AlertBanner>}
              {updateSuccess && <AlertBanner tone="success">{t.common.save}</AlertBanner>}

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <SelectField
                  label={t.common.status}
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                >
                  <option value="">
                    {(t.statuses as Record<string, string>)[item.status] ?? item.status}
                  </option>
                  {validTransitions.map((st) => (
                    <option key={st} value={st}>
                      {(t.statuses as Record<string, string>)[st] ?? st}
                    </option>
                  ))}
                </SelectField>

                <SelectField
                  label={t.common.priority}
                  value={nextPriority}
                  onChange={(e) => setNextPriority(e.target.value as PriorityLevel)}
                >
                  <option value="low">{t.priorities.low}</option>
                  <option value="normal">{t.priorities.normal}</option>
                  <option value="high">{t.priorities.high}</option>
                  <option value="urgent">{t.priorities.urgent}</option>
                </SelectField>

                {departments.length > 0 ? (
                  <SelectField
                    label={t.grievances.department}
                    value={nextDeptId}
                    onChange={(e) => setNextDeptId(e.target.value)}
                  >
                    <option value="">{t.common.none}</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {localizedDepartmentName(d, language)}
                      </option>
                    ))}
                  </SelectField>
                ) : (
                  <InputField
                    label={`${t.grievances.department} UUID`}
                    value={nextDeptId}
                    onChange={(e) => setNextDeptId(e.target.value)}
                  />
                )}

                {users.length > 0 ? (
                  <SelectField
                    label={t.grievances.assignedUser}
                    value={nextAssigneeId}
                    onChange={(e) => setNextAssigneeId(e.target.value)}
                  >
                    <option value="">{t.common.none}</option>
                    {users
                      .filter((u) => u.is_active)
                      .map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.full_name} (@{u.username})
                        </option>
                      ))}
                  </SelectField>
                ) : (
                  <InputField
                    label={`${t.grievances.assignedUser} UUID`}
                    value={nextAssigneeId}
                    onChange={(e) => setNextAssigneeId(e.target.value)}
                  />
                )}
              </div>

              {effectiveStatus === "resolved" && (
                <TextareaField
                  label={t.grievances.resolutionSummary}
                  hint={t.grievances.resolutionRequiredHint}
                  value={resolutionSummary}
                  onChange={(e) => setResolutionSummary(e.target.value)}
                />
              )}

              <div className="flex justify-end">
                <Button type="submit" loading={saving} icon={<Save className="h-3.5 w-3.5" />}>
                  {t.common.save}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}
    </div>
  );
}
