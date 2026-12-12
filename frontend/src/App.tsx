import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { PermissionRoute, ProtectedRoute } from "./auth/RouteGuard";
import { AppShell } from "./components/layout/AppShell";
import { LoadingState } from "./components/ui";
import { I18nProvider } from "./i18n";
import { LoginPage } from "./pages/LoginPage";
import { ThemeProvider } from "./theme";

const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const ConstituenciesPage = lazy(() => import("./pages/ConstituenciesPage").then((m) => ({ default: m.ConstituenciesPage })));
const ConstituencyDetailPage = lazy(() => import("./pages/ConstituencyDetailPage").then((m) => ({ default: m.ConstituencyDetailPage })));
const DepartmentsPage = lazy(() => import("./pages/DepartmentsPage").then((m) => ({ default: m.DepartmentsPage })));
const GrievancesPage = lazy(() => import("./pages/GrievancesPage").then((m) => ({ default: m.GrievancesPage })));
const GrievanceDetailPage = lazy(() => import("./pages/GrievanceDetailPage").then((m) => ({ default: m.GrievanceDetailPage })));
const OfficeTasksPage = lazy(() => import("./pages/OfficeTasksPage").then((m) => ({ default: m.OfficeTasksPage })));
const OfficeTaskDetailPage = lazy(() => import("./pages/OfficeTaskDetailPage").then((m) => ({ default: m.OfficeTaskDetailPage })));
const DevelopmentWorksPage = lazy(() => import("./pages/DevelopmentWorksPage").then((m) => ({ default: m.DevelopmentWorksPage })));
const DevelopmentWorkDetailPage = lazy(() => import("./pages/DevelopmentWorkDetailPage").then((m) => ({ default: m.DevelopmentWorkDetailPage })));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage").then((m) => ({ default: m.DocumentsPage })));
const DocumentDetailPage = lazy(() => import("./pages/DocumentDetailPage").then((m) => ({ default: m.DocumentDetailPage })));
const AIAssistantPage = lazy(() => import("./pages/AIAssistantPage").then((m) => ({ default: m.AIAssistantPage })));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })));
const NewsMonitoringPage = lazy(() => import("./pages/NewsMonitoringPage").then((m) => ({ default: m.NewsMonitoringPage })));
const IssueMonitoringPage = lazy(() => import("./pages/IssueMonitoringPage").then((m) => ({ default: m.IssueMonitoringPage })));
const SocialContentPage = lazy(() => import("./pages/SocialContentPage").then((m) => ({ default: m.SocialContentPage })));
const AdminUsersPage = lazy(() => import("./pages/AdminUsersPage").then((m) => ({ default: m.AdminUsersPage })));
const AdminRolesPage = lazy(() => import("./pages/AdminRolesPage").then((m) => ({ default: m.AdminRolesPage })));
const AdminScopesPage = lazy(() => import("./pages/AdminScopesPage").then((m) => ({ default: m.AdminScopesPage })));
const AdminAuditPage = lazy(() => import("./pages/AdminAuditPage").then((m) => ({ default: m.AdminAuditPage })));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage })));
const NotificationPreferencesPage = lazy(() => import("./pages/NotificationPreferencesPage").then((m) => ({ default: m.NotificationPreferencesPage })));

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/*"
        element={
          <ProtectedRoute>
            <AppShell>
              <Suspense fallback={<LoadingState />}>
                <Routes>
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/profile" element={<ProfilePage />} />
                  <Route path="/notification-preferences" element={<NotificationPreferencesPage />} />

                  <Route
                    path="/constituencies"
                    element={
                      <PermissionRoute permission="constituency.view">
                        <ConstituenciesPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/constituencies/:id"
                    element={
                      <PermissionRoute permission="constituency.view">
                        <ConstituencyDetailPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/departments"
                    element={
                      <PermissionRoute permission="departments.view">
                        <DepartmentsPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/grievances"
                    element={
                      <PermissionRoute permission="grievances.view">
                        <GrievancesPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/grievances/:id"
                    element={
                      <PermissionRoute permission="grievances.view">
                        <GrievanceDetailPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/office-tasks"
                    element={
                      <PermissionRoute permission="office_tasks.view">
                        <OfficeTasksPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/office-tasks/:id"
                    element={
                      <PermissionRoute permission="office_tasks.view">
                        <OfficeTaskDetailPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/development-works"
                    element={
                      <PermissionRoute permission="development.view">
                        <DevelopmentWorksPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/development-works/:id"
                    element={
                      <PermissionRoute permission="development.view">
                        <DevelopmentWorkDetailPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/documents"
                    element={
                      <PermissionRoute permission="documents.view">
                        <DocumentsPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/documents/:id"
                    element={
                      <PermissionRoute permission="documents.view">
                        <DocumentDetailPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/ai-assistant"
                    element={
                      <PermissionRoute permission="ai.assistant.use">
                        <AIAssistantPage />
                      </PermissionRoute>
                    }
                  />

                  <Route
                    path="/news-intelligence"
                    element={
                      <PermissionRoute permission="news_monitoring.view">
                        <NewsMonitoringPage />
                      </PermissionRoute>
                    }
                  />
                  <Route path="/issues" element={<PermissionRoute permission="issues.view"><IssueMonitoringPage /></PermissionRoute>} />
                  <Route path="/content" element={<PermissionRoute permission="content.view"><SocialContentPage /></PermissionRoute>} />
                  <Route path="/reports-analytics" element={<PermissionRoute permission="reports.view"><AnalyticsPage /></PermissionRoute>} />

                  <Route
                    path="/admin/users"
                    element={
                      <PermissionRoute permission="users.view">
                        <AdminUsersPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/admin/roles"
                    element={
                      <PermissionRoute permission="roles.view">
                        <AdminRolesPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/admin/scopes"
                    element={
                      <PermissionRoute permission="access_scopes.view">
                        <AdminScopesPage />
                      </PermissionRoute>
                    }
                  />
                  <Route
                    path="/admin/audit"
                    element={
                      <PermissionRoute permission="audit.view">
                        <AdminAuditPage />
                      </PermissionRoute>
                    }
                  />

                  <Route path="*" element={<NotFoundPage />} />
                </Routes>
              </Suspense>
            </AppShell>
          </ProtectedRoute>
        }
      />
    </Routes>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <I18nProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </I18nProvider>
    </ThemeProvider>
  );
}
