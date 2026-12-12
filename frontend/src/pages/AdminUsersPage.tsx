import { Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, adminApi, type RoleRecord, type UserRecord } from "../api";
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
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime } from "../utils/format";

export function AdminUsersPage() {
  const { profile, hasPermission } = useAuth();
  const { language, t } = useI18n();
  const isSuperAdmin = Boolean(profile?.user.is_super_admin);
  const canManage = hasPermission("users.manage");

  const [users, setUsers] = useState<UserRecord[]>([]);
  const [roles, setRoles] = useState<RoleRecord[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Create user modal
  const [createOpen, setCreateOpen] = useState(false);
  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [mobile, setMobile] = useState("");
  const [password, setPassword] = useState("");
  const [roleId, setRoleId] = useState<number>(0);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await adminApi.listUsers();
      setUsers(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (hasPermission("roles.view")) {
      adminApi.listRoles().then(setRoles).catch(() => {});
    }
  }, [hasPermission]);

  const handleToggleStatus = async (user: UserRecord) => {
    setActionError(null);
    try {
      await adminApi.updateUserStatus(user.id, !user.is_active);
      await load();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (fullName.trim().length < 2 || username.trim().length < 3 || password.length < 12 || !roleId) {
      setFormError(t.common.invalidForm);
      return;
    }
    setSaving(true);
    try {
      await adminApi.createUser({
        full_name: fullName.trim(),
        username: username.trim(),
        email: email.trim() || null,
        mobile: mobile.trim() || null,
        password,
        role_id: roleId,
      });
      setCreateOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const filtered = users.filter((u) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      u.full_name.toLowerCase().includes(q) ||
      u.username.toLowerCase().includes(q) ||
      (u.email ?? "").toLowerCase().includes(q)
    );
  });

  const nonSuperAdminRoles = roles.filter((r) => r.name.toLowerCase() !== "super admin");

  const columns: ColumnDef<UserRecord>[] = [
    {
      key: "user",
      header: t.admin.fullName,
      render: (row) => (
        <div>
          <p className="font-semibold">{row.full_name}</p>
          <p className="font-mono text-xs text-[var(--text-muted)]">@{row.username}</p>
        </div>
      ),
    },
    {
      key: "contact",
      header: t.admin.email,
      render: (row) => (
        <div className="text-xs">
          <p>{row.email || "—"}</p>
          <p className="text-[var(--text-muted)]">{row.mobile || ""}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={row.is_active ? "success" : "neutral"}>
            {row.is_active ? t.common.active : t.common.inactive}
          </Badge>
          {row.is_super_admin && (
            <Badge tone="info">
              <ShieldCheck className="mr-1 h-3 w-3" />
              {t.app.superAdmin}
            </Badge>
          )}
        </div>
      ),
    },
    {
      key: "created",
      header: t.common.createdAt,
      render: (row) => (
        <span className="text-xs text-[var(--text-muted)]">
          {formatDateTime(row.created_at, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) =>
        canManage && row.id !== profile?.user.id ? (
          <Button
            variant={row.is_active ? "outline" : "secondary"}
            size="sm"
            onClick={() => void handleToggleStatus(row)}
          >
            {row.is_active ? t.admin.deactivate : t.admin.activate}
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.admin.usersTitle}
        subtitle={t.admin.usersSubtitle}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.administration },
          { label: t.nav.users },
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
            {canManage && isSuperAdmin && (
              <Button
                size="sm"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => {
                  setFullName("");
                  setUsername("");
                  setEmail("");
                  setMobile("");
                  setPassword("");
                  setRoleId(nonSuperAdminRoles[0]?.id ?? 0);
                  setFormError(null);
                  setCreateOpen(true);
                }}
              >
                {t.admin.newUser}
              </Button>
            )}
          </>
        }
      />

      {actionError && <AlertBanner tone="danger">{actionError}</AlertBanner>}

      <div className="max-w-sm">
        <InputField
          label={t.common.search}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <DataTable
        columns={columns}
        rows={filtered}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-semibold">{row.full_name}</p>
                <p className="font-mono text-xs text-[var(--text-muted)]">@{row.username}</p>
              </div>
              <Badge tone={row.is_active ? "success" : "neutral"}>
                {row.is_active ? t.common.active : t.common.inactive}
              </Badge>
            </div>
            {canManage && row.id !== profile?.user.id && (
              <Button
                variant="outline"
                size="sm"
                className="w-full"
                onClick={() => void handleToggleStatus(row)}
              >
                {row.is_active ? t.admin.deactivate : t.admin.activate}
              </Button>
            )}
          </div>
        )}
      />

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title={t.admin.newUser}>
        <form onSubmit={handleCreate} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <InputField
            label={t.admin.fullName}
            requiredMark
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            maxLength={200}
          />
          <InputField
            label={t.admin.username}
            requiredMark
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            maxLength={100}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.admin.email}
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <InputField
              label={t.admin.mobile}
              value={mobile}
              onChange={(e) => setMobile(e.target.value)}
            />
          </div>
          <InputField
            label={t.admin.password}
            type="password"
            requiredMark
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={12}
          />
          {nonSuperAdminRoles.length > 0 ? (
            <SelectField
              label={t.admin.role}
              requiredMark
              value={roleId || ""}
              onChange={(e) => setRoleId(Number(e.target.value))}
            >
              <option value="">{t.common.selectOption}</option>
              {nonSuperAdminRoles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </SelectField>
          ) : (
            <InputField
              label={`${t.admin.role} ID`}
              type="number"
              requiredMark
              value={roleId || ""}
              onChange={(e) => setRoleId(Number(e.target.value))}
            />
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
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
