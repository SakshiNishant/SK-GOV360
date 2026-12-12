import { ShieldCheck, User as UserIcon } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { AlertBanner, Badge, Card, CardBody, CardHeader, PageHeader } from "../components/ui";
import { useI18n } from "../i18n";

export function ProfilePage() {
  const { profile } = useAuth();
  const { t } = useI18n();

  if (!profile) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.auth.profileTitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.app.profile }]}
      />

      <AlertBanner tone="info">{t.auth.sensitiveNote}</AlertBanner>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={profile.user.full_name} subtitle={`@${profile.user.username}`} />
          <CardBody className="space-y-3 text-sm">
            <div className="flex items-center gap-2">
              <UserIcon className="h-4 w-4 text-[var(--text-muted)]" />
              <span className="text-[var(--text-secondary)]">{t.admin.email}:</span>
              <span className="font-medium">{profile.user.email || "—"}</span>
            </div>
            <div className="flex items-center gap-2">
              <UserIcon className="h-4 w-4 text-[var(--text-muted)]" />
              <span className="text-[var(--text-secondary)]">{t.admin.mobile}:</span>
              <span className="font-medium">{profile.user.mobile || "—"}</span>
            </div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[var(--text-muted)]" />
              <span className="text-[var(--text-secondary)]">{t.app.superAdmin}:</span>
              <Badge tone={profile.user.is_super_admin ? "info" : "neutral"}>
                {profile.user.is_super_admin ? t.common.yes : t.common.no}
              </Badge>
            </div>
            <div className="pt-2">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                {t.auth.rolesAssigned}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {profile.roles.length === 0 ? (
                  <span className="text-xs text-[var(--text-muted)]">{t.common.none}</span>
                ) : (
                  profile.roles.map((role) => (
                    <Badge key={role} tone="info">
                      {role}
                    </Badge>
                  ))
                )}
              </div>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title={t.auth.effectivePermissions}
            subtitle={`${profile.permissions.length}`}
          />
          <CardBody>
            {profile.permissions.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">{t.common.none}</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {profile.permissions.map((perm) => (
                  <Badge
                    key={perm}
                    tone={perm.startsWith("grievances.contact") || perm.startsWith("grievances.content") ? "warning" : "neutral"}
                  >
                    {perm}
                  </Badge>
                ))}
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
