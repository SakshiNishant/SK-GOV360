import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { useI18n } from "../i18n";
import { LoadingState, ErrorState } from "../components/ui/Feedback";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const { t } = useI18n();
  const location = useLocation();

  if (status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] p-6">
        <LoadingState message={t.common.loading} />
      </div>
    );
  }

  if (status === "unauthenticated") {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return <>{children}</>;
}

export function PermissionRoute({
  permission,
  anyOf,
  requireSuperAdmin = false,
  children,
}: {
  permission?: string;
  anyOf?: string[];
  requireSuperAdmin?: boolean;
  children: ReactNode;
}) {
  const { profile, hasPermission, hasAnyPermission } = useAuth();
  const { t } = useI18n();

  if (requireSuperAdmin && !profile?.user.is_super_admin) {
    return (
      <ErrorState
        title={t.common.accessDeniedTitle}
        description={t.common.accessDeniedDesc}
      />
    );
  }

  if (permission && !hasPermission(permission)) {
    return (
      <ErrorState
        title={t.common.accessDeniedTitle}
        description={t.common.accessDeniedDesc}
      />
    );
  }

  if (anyOf && !hasAnyPermission(anyOf)) {
    return (
      <ErrorState
        title={t.common.accessDeniedTitle}
        description={t.common.accessDeniedDesc}
      />
    );
  }

  return <>{children}</>;
}
