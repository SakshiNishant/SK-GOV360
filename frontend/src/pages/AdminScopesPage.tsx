import { Plus, RefreshCw, ShieldOff } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  adminApi,
  constituencyApi,
  departmentsApi,
  type Constituency,
  type Department,
  type GeographyLevel,
  type OrganizationLevel,
  type ScopeAssignment,
  type UserRecord,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  InputField,
  Modal,
  PageHeader,
  SelectField,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime, localizedDepartmentName } from "../utils/format";

export function AdminScopesPage() {
  const { profile, hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("access_scopes.manage");

  const [users, setUsers] = useState<UserRecord[]>([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [assignments, setAssignments] = useState<ScopeAssignment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  // Grant Modal
  const [grantOpen, setGrantOpen] = useState(false);
  const [geoLevel, setGeoLevel] = useState<GeographyLevel | "">("");
  const [geoConstituencyId, setGeoConstituencyId] = useState("");
  const [geoName, setGeoName] = useState("");
  const [orgLevel, setOrgLevel] = useState<OrganizationLevel | "">("");
  const [orgDeptId, setOrgDeptId] = useState("");
  const [orgOfficeId, setOrgOfficeId] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (hasPermission("users.view")) {
      adminApi
        .listUsers()
        .then((list) => {
          setUsers(list);
          if (list.length > 0) setSelectedUserId((prev) => prev || list[0].id);
        })
        .catch(() => {});
    }
    if (hasPermission("constituency.view")) {
      constituencyApi.list().then(setConstituencies).catch(() => {});
    }
    if (hasPermission("departments.view")) {
      departmentsApi.list(false).then(setDepartments).catch(() => {});
    }
  }, [hasPermission]);

  const loadScopes = useCallback(async () => {
    if (!selectedUserId) {
      setAssignments([]);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const list = await adminApi.listUserScopes(selectedUserId, includeInactive);
      setAssignments(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, includeInactive, t.common.errorTitle]);

  useEffect(() => {
    void loadScopes();
  }, [loadScopes]);

  const handleGrant = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedUserId) return;
    setFormError(null);
    if ((!geoLevel && !orgLevel) || !expiresAt || reason.trim().length < 5) {
      setFormError(t.common.invalidForm);
      return;
    }
    setSaving(true);
    try {
      await adminApi.grantUserScope(selectedUserId, {
        geography_level: geoLevel || null,
        constituency_id: geoLevel === "constituency" ? geoConstituencyId.trim() : null,
        geography_name:
          geoLevel === "district" || geoLevel === "state" ? geoName.trim() : null,
        organization_level: orgLevel || null,
        department_id: orgLevel === "department" ? orgDeptId.trim() : null,
        office_id: orgLevel === "office" ? orgOfficeId.trim() : null,
        expires_at: new Date(expiresAt).toISOString(),
        reason: reason.trim(),
      });
      setGrantOpen(false);
      await loadScopes();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const handleRevoke = async (assignmentId: string) => {
    try {
      await adminApi.revokeScope(assignmentId);
      await loadScopes();
    } catch (err) {
      setError({ message: err instanceof ApiError ? err.detail : t.common.errorTitle });
    }
  };

  const columns: ColumnDef<ScopeAssignment>[] = [
    {
      key: "geography",
      header: t.documents.geographyLevel,
      render: (row) =>
        row.geography_level ? (
          <div className="text-xs">
            <Badge tone="info">{row.geography_level}</Badge>
            <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
              {row.constituency_id || row.geography_name}
            </p>
          </div>
        ) : (
          "—"
        ),
    },
    {
      key: "organization",
      header: t.documents.organizationLevel,
      render: (row) =>
        row.organization_level ? (
          <div className="text-xs">
            <Badge tone="neutral">{row.organization_level}</Badge>
            <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
              {row.department_id || row.office_id}
            </p>
          </div>
        ) : (
          "—"
        ),
    },
    {
      key: "reason",
      header: t.admin.reason,
      render: (row) => <span className="text-xs">{row.reason}</span>,
    },
    {
      key: "expires",
      header: t.admin.expiresAt,
      render: (row) => (
        <div className="text-xs">
          <p>{formatDateTime(row.expires_at, language)}</p>
          {row.revoked_at && (
            <Badge tone="danger" className="mt-1">
              {t.admin.revoked}
            </Badge>
          )}
        </div>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) =>
        canManage && !row.revoked_at ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleRevoke(row.id)}
            icon={<ShieldOff className="h-3.5 w-3.5 text-red-500" />}
          >
            {t.admin.revoke}
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.admin.scopesTitle}
        subtitle={t.admin.scopesSubtitle}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.administration },
          { label: t.nav.scopes },
        ]}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadScopes()}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              {t.common.refresh}
            </Button>
            {canManage && selectedUserId && (
              <Button
                size="sm"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => {
                  setGeoLevel("");
                  setGeoConstituencyId(constituencies[0]?.id ?? "");
                  setGeoName("");
                  setOrgLevel("");
                  setOrgDeptId("");
                  setOrgOfficeId("");
                  setExpiresAt("");
                  setReason("");
                  setFormError(null);
                  setGrantOpen(true);
                }}
              >
                {t.admin.grantScope}
              </Button>
            )}
          </>
        }
      />

      {profile && !profile.scope_assignments_enabled && (
        <AlertBanner tone="warning">{t.app.scopeDisabledNotice}</AlertBanner>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[260px] flex-1 max-w-md">
          {users.length > 0 ? (
            <SelectField
              label={t.admin.selectUser}
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
            >
              <option value="">{t.common.selectOption}</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} (@{u.username})
                </option>
              ))}
            </SelectField>
          ) : (
            <InputField
              label={`${t.admin.selectUser} UUID`}
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
            />
          )}
        </div>
        <label className="flex h-[38px] items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-secondary)] cursor-pointer">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => setIncludeInactive(e.target.checked)}
          />
          <span>{t.admin.includeInactiveScopes}</span>
        </label>
      </div>

      {selectedUserId && (
        <DataTable
          columns={columns}
          rows={assignments}
          rowKey={(r) => r.id}
          loading={loading}
          error={error}
          onRetry={() => void loadScopes()}
          renderMobileCard={(row) => (
            <div className="space-y-2 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {row.geography_level && <Badge tone="info">{row.geography_level}</Badge>}
                {row.organization_level && <Badge tone="neutral">{row.organization_level}</Badge>}
                {row.revoked_at && <Badge tone="danger">{t.admin.revoked}</Badge>}
              </div>
              <p>{row.reason}</p>
              <p className="text-[var(--text-muted)]">
                {t.admin.expiresAt}: {formatDateTime(row.expires_at, language)}
              </p>
              {canManage && !row.revoked_at && (
                <Button variant="outline" size="sm" onClick={() => void handleRevoke(row.id)}>
                  {t.admin.revoke}
                </Button>
              )}
            </div>
          )}
        />
      )}

      <Modal open={grantOpen} onClose={() => setGrantOpen(false)} title={t.admin.grantScope} size="lg">
        <form onSubmit={handleGrant} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <div className="grid gap-3 sm:grid-cols-2">
            <SelectField
              label={t.documents.geographyLevel}
              value={geoLevel}
              onChange={(e) => setGeoLevel(e.target.value as GeographyLevel | "")}
            >
              <option value="">{t.common.none}</option>
              <option value="constituency">{t.nav.constituency}</option>
              <option value="district">{t.constituency.district}</option>
              <option value="state">{t.constituency.state}</option>
            </SelectField>

            {geoLevel === "constituency" &&
              (constituencies.length > 0 ? (
                <SelectField
                  label={t.nav.constituency}
                  requiredMark
                  value={geoConstituencyId}
                  onChange={(e) => setGeoConstituencyId(e.target.value)}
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
                  value={geoConstituencyId}
                  onChange={(e) => setGeoConstituencyId(e.target.value)}
                />
              ))}

            {(geoLevel === "district" || geoLevel === "state") && (
              <InputField
                label={t.documents.geographyName}
                requiredMark
                value={geoName}
                onChange={(e) => setGeoName(e.target.value)}
              />
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <SelectField
              label={t.documents.organizationLevel}
              value={orgLevel}
              onChange={(e) => setOrgLevel(e.target.value as OrganizationLevel | "")}
            >
              <option value="">{t.common.none}</option>
              <option value="department">{t.nav.departments}</option>
              <option value="office">{t.officeTasks.office}</option>
            </SelectField>

            {orgLevel === "department" &&
              (departments.length > 0 ? (
                <SelectField
                  label={t.nav.departments}
                  requiredMark
                  value={orgDeptId}
                  onChange={(e) => setOrgDeptId(e.target.value)}
                >
                  <option value="">{t.common.selectOption}</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {localizedDepartmentName(d, language)}
                    </option>
                  ))}
                </SelectField>
              ) : (
                <InputField
                  label={`${t.nav.departments} UUID`}
                  requiredMark
                  value={orgDeptId}
                  onChange={(e) => setOrgDeptId(e.target.value)}
                />
              ))}

            {orgLevel === "office" && (
              <InputField
                label={`${t.officeTasks.office} UUID`}
                requiredMark
                value={orgOfficeId}
                onChange={(e) => setOrgOfficeId(e.target.value)}
              />
            )}
          </div>

          <InputField
            label={t.admin.expiresAt}
            type="datetime-local"
            requiredMark
            value={expiresAt}
            onChange={(e) => setExpiresAt(e.target.value)}
          />

          <TextareaField
            label={t.admin.reason}
            requiredMark
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={1000}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setGrantOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {t.admin.grantScope}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
