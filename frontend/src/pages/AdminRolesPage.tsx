import { Edit2, Plus, RefreshCw, Save, Shield } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  adminApi,
  type PermissionRecord,
  type RoleRecord,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  ErrorState,
  InputField,
  LoadingState,
  Modal,
  PageHeader,
  TextareaField,
} from "../components/ui";
import { useI18n } from "../i18n";

const SENSITIVE_CODES = new Set(["grievances.contact.view", "grievances.content.view"]);

export function AdminRolesPage() {
  const { profile, hasPermission } = useAuth();
  const { t } = useI18n();
  const canManage = hasPermission("roles.manage") && Boolean(profile?.user.is_super_admin);

  const [roles, setRoles] = useState<RoleRecord[]>([]);
  const [allPermissions, setAllPermissions] = useState<PermissionRecord[]>([]);
  const [selectedRole, setSelectedRole] = useState<RoleRecord | null>(null);
  const [selectedPermIds, setSelectedPermIds] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [permLoading, setPermLoading] = useState(false);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);
  const [saveMsg, setSaveMsg] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [savingPerms, setSavingPerms] = useState(false);

  // Role create/edit modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRole, setEditingRole] = useState<RoleRecord | null>(null);
  const [roleName, setRoleName] = useState("");
  const [roleDesc, setRoleDesc] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [savingRole, setSavingRole] = useState(false);

  const loadRolePerms = useCallback(async (role: RoleRecord) => {
    setSelectedRole(role);
    setPermLoading(true);
    setSaveMsg(null);
    try {
      const res = await adminApi.getRolePermissions(role.id);
      setSelectedPermIds(new Set(res.permissions.map((p) => p.id)));
    } catch (err) {
      setSaveMsg({
        tone: "danger",
        text: err instanceof ApiError ? err.detail : t.common.errorTitle,
      });
    } finally {
      setPermLoading(false);
    }
  }, [t.common.errorTitle]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rolesRes, permsRes] = await Promise.all([
        adminApi.listRoles(),
        adminApi.listPermissions(),
      ]);
      setRoles(rolesRes);
      setAllPermissions(permsRes);
      if (rolesRes.length > 0) {
        const current = selectedRole
          ? rolesRes.find((r) => r.id === selectedRole.id) ?? rolesRes[0]
          : rolesRes[0];
        await loadRolePerms(current);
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
  }, [selectedRole, loadRolePerms, t.common.errorTitle]);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const isProtectedRole = selectedRole?.name.toLowerCase() === "super admin";

  const handleSavePermissions = async () => {
    if (!selectedRole || isProtectedRole) return;
    setSavingPerms(true);
    setSaveMsg(null);
    try {
      const res = await adminApi.updateRolePermissions(selectedRole.id, Array.from(selectedPermIds));
      setSelectedPermIds(new Set(res.permissions.map((p) => p.id)));
      setSaveMsg({ tone: "success", text: t.common.save });
    } catch (err) {
      setSaveMsg({
        tone: "danger",
        text: err instanceof ApiError ? err.detail : t.common.errorTitle,
      });
    } finally {
      setSavingPerms(false);
    }
  };

  const handleSaveRole = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (roleName.trim().length < 2) {
      setFormError(t.common.invalidForm);
      return;
    }
    setSavingRole(true);
    try {
      if (editingRole) {
        await adminApi.updateRole(editingRole.id, {
          name: editingRole.is_system_role ? undefined : roleName.trim(),
          description: roleDesc.trim() || null,
        });
      } else {
        await adminApi.createRole({
          name: roleName.trim(),
          description: roleDesc.trim() || null,
        });
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSavingRole(false);
    }
  };

  if (loading) return <LoadingState />;
  if (error) {
    return (
      <ErrorState
        description={error.message}
        isForbidden={error.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.admin.rolesTitle}
        subtitle={t.admin.rolesSubtitle}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.administration },
          { label: t.nav.roles },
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
                  setEditingRole(null);
                  setRoleName("");
                  setRoleDesc("");
                  setFormError(null);
                  setModalOpen(true);
                }}
              >
                {t.admin.newRole}
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-4">
          <CardHeader title={t.nav.roles} />
          <CardBody className="space-y-1.5 p-2.5">
            {roles.map((role) => {
              const active = selectedRole?.id === role.id;
              return (
                <div
                  key={role.id}
                  className={`flex items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-sm transition-colors ${
                    active
                      ? "border-[var(--accent-primary)] bg-[var(--accent-soft)]"
                      : "border-transparent hover:bg-[var(--bg-subtle)]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => void loadRolePerms(role)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left cursor-pointer"
                  >
                    <Shield className="h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
                    <div className="min-w-0">
                      <p className="truncate font-semibold">{role.name}</p>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        {role.is_system_role ? t.admin.systemRole : t.admin.customRole}
                      </p>
                    </div>
                  </button>
                  {canManage && role.name.toLowerCase() !== "super admin" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t.admin.editRole}
                      onClick={() => {
                        setEditingRole(role);
                        setRoleName(role.name);
                        setRoleDesc(role.description ?? "");
                        setFormError(null);
                        setModalOpen(true);
                      }}
                      icon={<Edit2 className="h-3.5 w-3.5" />}
                    />
                  )}
                </div>
              );
            })}
          </CardBody>
        </Card>

        <Card className="lg:col-span-8">
          <CardHeader
            title={
              selectedRole
                ? `${t.admin.permissionsMatrix} — ${selectedRole.name}`
                : t.admin.permissionsMatrix
            }
            subtitle={selectedRole?.description ?? undefined}
            action={
              canManage &&
              selectedRole &&
              !isProtectedRole && (
                <Button
                  size="sm"
                  loading={savingPerms}
                  onClick={() => void handleSavePermissions()}
                  icon={<Save className="h-3.5 w-3.5" />}
                >
                  {t.admin.savePermissions}
                </Button>
              )
            }
          />
          <CardBody className="space-y-3">
            {isProtectedRole && <AlertBanner tone="info">{t.admin.protectedSuperAdmin}</AlertBanner>}
            {saveMsg && <AlertBanner tone={saveMsg.tone}>{saveMsg.text}</AlertBanner>}

            {permLoading ? (
              <LoadingState />
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {allPermissions.map((perm) => {
                  const checked = selectedPermIds.has(perm.id);
                  const isSensitive = SENSITIVE_CODES.has(perm.code);
                  return (
                    <label
                      key={perm.id}
                      className={`flex items-start gap-2.5 rounded-lg border p-2.5 text-xs ${
                        checked
                          ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)]/50"
                          : "border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
                      } ${canManage && !isProtectedRole ? "cursor-pointer" : "opacity-85"}`}
                    >
                      <input
                        type="checkbox"
                        className="mt-0.5"
                        disabled={!canManage || isProtectedRole}
                        checked={checked}
                        onChange={(e) => {
                          setSelectedPermIds((prev) => {
                            const next = new Set(prev);
                            if (e.target.checked) next.add(perm.id);
                            else next.delete(perm.id);
                            return next;
                          });
                        }}
                      />
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono font-semibold text-[var(--text-primary)]">
                            {perm.code}
                          </span>
                          {isSensitive && (
                            <Badge tone="warning">{t.admin.sensitivePermTag}</Badge>
                          )}
                        </div>
                        {perm.description && (
                          <p className="text-[11px] text-[var(--text-muted)]">{perm.description}</p>
                        )}
                      </div>
                    </label>
                  );
                })}
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingRole ? t.admin.editRole : t.admin.newRole}
      >
        <form onSubmit={handleSaveRole} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}
          <InputField
            label={t.admin.roleName}
            requiredMark
            disabled={Boolean(editingRole?.is_system_role)}
            value={roleName}
            onChange={(e) => setRoleName(e.target.value)}
            maxLength={100}
          />
          <TextareaField
            label={t.common.description}
            value={roleDesc}
            onChange={(e) => setRoleDesc(e.target.value)}
            maxLength={2000}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={savingRole}>
              {editingRole ? t.common.save : t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
