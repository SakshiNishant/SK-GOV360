import { Eye, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  constituencyApi,
  departmentsApi,
  grievancesApi,
  type Area,
  type Constituency,
  type Department,
  type Grievance,
  type GrievanceChannel,
  type GrievanceStatus,
  type Language,
  type PriorityLevel,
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

const GRIEVANCE_STATUSES: GrievanceStatus[] = [
  "submitted",
  "triaged",
  "in_progress",
  "waiting_on_department",
  "resolved",
  "closed",
  "rejected",
];

const LIMIT = 25;

export function GrievancesPage() {
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("grievances.manage");
  const canViewConstituencies = hasPermission("constituency.view");
  const canViewDepartments = hasPermission("departments.view");

  const [items, setItems] = useState<Grievance[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [constituencyId, setConstituencyId] = useState("");
  const [statusFilter, setStatusFilter] = useState<GrievanceStatus | "">("");
  const [offset, setOffset] = useState(0);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  // Create Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [formConstId, setFormConstId] = useState("");
  const [formAreaId, setFormAreaId] = useState("");
  const [formAreas, setFormAreas] = useState<Area[]>([]);
  const [formDeptId, setFormDeptId] = useState("");
  const [category, setCategory] = useState("water_supply");
  const [priority, setPriority] = useState<PriorityLevel>("normal");
  const [formLang, setFormLang] = useState<Language>("mr");
  const [channel, setChannel] = useState<GrievanceChannel>("office");
  const [citizenName, setCitizenName] = useState("");
  const [citizenMobile, setCitizenMobile] = useState("");
  const [citizenEmail, setCitizenEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await grievancesApi.list({
        constituency_id: constituencyId || undefined,
        status: statusFilter,
        limit: LIMIT,
        offset,
      });
      setItems(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [constituencyId, statusFilter, offset, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (canViewConstituencies) {
      constituencyApi.list().then(setConstituencies).catch(() => {});
    }
    if (canViewDepartments) {
      departmentsApi.list(false).then(setDepartments).catch(() => {});
    }
  }, [canViewConstituencies, canViewDepartments]);

  useEffect(() => {
    if (!formConstId || !canViewConstituencies) {
      setFormAreas([]);
      return;
    }
    constituencyApi.listAreas(formConstId).then(setFormAreas).catch(() => setFormAreas([]));
  }, [formConstId, canViewConstituencies]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!formConstId) {
      setFormError(t.common.invalidForm);
      return;
    }
    if (!/^[a-z][a-z0-9_]{1,79}$/.test(category.trim())) {
      setFormError(t.grievances.invalidCategory);
      return;
    }
    if (!citizenName.trim() || !subject.trim() || !description.trim()) {
      setFormError(t.common.invalidForm);
      return;
    }
    if (!citizenMobile.trim() && !citizenEmail.trim()) {
      setFormError(t.grievances.contactChannelRequired);
      return;
    }

    setSaving(true);
    try {
      await grievancesApi.create({
        constituency_id: formConstId,
        area_id: formAreaId || null,
        department_id: formDeptId || null,
        category: category.trim(),
        priority,
        language: formLang,
        channel,
        citizen_name: citizenName.trim(),
        citizen_mobile: citizenMobile.trim() || null,
        citizen_email: citizenEmail.trim() || null,
        subject: subject.trim(),
        description: description.trim(),
      });
      setModalOpen(false);
      setOffset(0);
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setFormError(t.grievances.cryptoUnavailable);
      } else {
        setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }
    } finally {
      setSaving(false);
    }
  };

  const columns: ColumnDef<Grievance>[] = [
    {
      key: "reference",
      header: t.grievances.referenceCode,
      render: (row) => (
        <div className="space-y-0.5">
          <Link
            to={`/grievances/${row.id}`}
            className="font-mono text-xs font-semibold text-[var(--accent-primary)] hover:underline"
          >
            {row.reference_code}
          </Link>
          <p className="text-xs text-[var(--text-muted)]">{row.category}</p>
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
      key: "channel",
      header: t.grievances.channel,
      render: (row) =>
        (t.grievances.channels as Record<string, string>)[row.channel] ?? row.channel,
    },
    {
      key: "created",
      header: t.common.createdAt,
      render: (row) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {formatDateTime(row.created_at, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => (
        <Link to={`/grievances/${row.id}`}>
          <Button variant="ghost" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>
            {t.common.viewDetails}
          </Button>
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.grievances.title}
        subtitle={t.grievances.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.grievances }]}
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
                  setFormConstId(constituencies[0]?.id ?? "");
                  setFormAreaId("");
                  setFormDeptId("");
                  setCitizenName("");
                  setCitizenMobile("");
                  setCitizenEmail("");
                  setSubject("");
                  setDescription("");
                  setFormError(null);
                  setModalOpen(true);
                }}
              >
                {t.grievances.newGrievance}
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {constituencies.length > 0 ? (
          <SelectField
            label={t.nav.constituency}
            value={constituencyId}
            onChange={(e) => {
              setConstituencyId(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">{t.common.all}</option>
            {constituencies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </SelectField>
        ) : (
          <InputField
            label={`${t.nav.constituency} UUID`}
            value={constituencyId}
            onChange={(e) => {
              setConstituencyId(e.target.value);
              setOffset(0);
            }}
          />
        )}

        <SelectField
          label={t.common.status}
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as GrievanceStatus | "");
            setOffset(0);
          }}
        >
          <option value="">{t.common.all}</option>
          {GRIEVANCE_STATUSES.map((st) => (
            <option key={st} value={st}>
              {(t.statuses as Record<string, string>)[st] ?? st}
            </option>
          ))}
        </SelectField>
      </div>

      <DataTable
        columns={columns}
        rows={items}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Link
                  to={`/grievances/${row.id}`}
                  className="font-mono text-xs font-semibold text-[var(--accent-primary)] hover:underline"
                >
                  {row.reference_code}
                </Link>
                <p className="text-xs text-[var(--text-muted)]">{row.category}</p>
              </div>
              <StatusBadge status={row.status} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <PriorityBadge priority={row.priority} />
              <span className="text-[var(--text-muted)]">{formatDateTime(row.created_at, language)}</span>
            </div>
            <Link to={`/grievances/${row.id}`} className="block pt-1">
              <Button variant="outline" size="sm" className="w-full">
                {t.common.viewDetails}
              </Button>
            </Link>
          </div>
        )}
      />

      <OffsetPagination offset={offset} limit={LIMIT} itemCount={items.length} onChange={setOffset} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={t.grievances.newGrievance}
        size="lg"
      >
        <form onSubmit={handleCreate} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <div className="grid gap-3 sm:grid-cols-2">
            {constituencies.length > 0 ? (
              <SelectField
                label={t.nav.constituency}
                requiredMark
                value={formConstId}
                onChange={(e) => {
                  setFormConstId(e.target.value);
                  setFormAreaId("");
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
            <InputField
              label={t.grievances.category}
              requiredMark
              hint={t.grievances.categoryHint}
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            />
            {departments.length > 0 && (
              <SelectField
                label={t.grievances.department}
                value={formDeptId}
                onChange={(e) => setFormDeptId(e.target.value)}
              >
                <option value="">{t.common.none}</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {localizedDepartmentName(d, language)}
                  </option>
                ))}
              </SelectField>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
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

            <SelectField
              label={t.common.languageLabel}
              value={formLang}
              onChange={(e) => setFormLang(e.target.value as Language)}
            >
              <option value="mr">मराठी</option>
              <option value="hi">हिन्दी</option>
              <option value="en">English</option>
            </SelectField>

            <SelectField
              label={t.grievances.channel}
              value={channel}
              onChange={(e) => setChannel(e.target.value as GrievanceChannel)}
            >
              <option value="office">{t.grievances.channels.office}</option>
              <option value="phone">{t.grievances.channels.phone}</option>
              <option value="email">{t.grievances.channels.email}</option>
              <option value="whatsapp">{t.grievances.channels.whatsapp}</option>
              <option value="web">{t.grievances.channels.web}</option>
              <option value="other">{t.grievances.channels.other}</option>
            </SelectField>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <InputField
              label={t.grievances.citizenName}
              requiredMark
              value={citizenName}
              onChange={(e) => setCitizenName(e.target.value)}
              maxLength={120}
            />
            <InputField
              label={t.grievances.citizenMobile}
              value={citizenMobile}
              onChange={(e) => setCitizenMobile(e.target.value)}
              maxLength={30}
            />
            <InputField
              label={t.grievances.citizenEmail}
              type="email"
              value={citizenEmail}
              onChange={(e) => setCitizenEmail(e.target.value)}
              maxLength={254}
            />
          </div>

          <InputField
            label={t.grievances.subject}
            requiredMark
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            maxLength={200}
          />

          <TextareaField
            label={t.grievances.narrative}
            requiredMark
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {t.common.submit}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
