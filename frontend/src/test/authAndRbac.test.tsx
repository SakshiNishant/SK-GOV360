import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { PermissionRoute, ProtectedRoute } from "../auth/RouteGuard";
import { AppShell } from "../components/layout/AppShell";
import { I18nProvider } from "../i18n";
import { GrievanceDetailPage } from "../pages/GrievanceDetailPage";
import { LoginPage } from "../pages/LoginPage";
import { ThemeProvider } from "../theme";

function renderWithProviders(initialEntry: string, children: React.ReactNode) {
  return render(
    <ThemeProvider>
      <I18nProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialEntry]}>{children}</MemoryRouter>
        </AuthProvider>
      </I18nProvider>
    </ThemeProvider>,
  );
}

describe("Authentication, RBAC Navigation, and Sensitive Grievance Guards", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    window.localStorage.setItem("sk_gov360_lang", "en");
    window.sessionStorage.clear();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users to /login and validates login form", async () => {
    renderWithProviders(
      "/dashboard",
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <div>Protected Dashboard</div>
            </ProtectedRoute>
          }
        />
      </Routes>,
    );

    expect(await screen.findByText("Sign in to SK-GOV360")).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(screen.getByText("Username or email must be at least 3 characters.")).toBeInTheDocument();
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
  });

  it("hides unauthorized modules in navigation and blocks direct route access", async () => {
    window.sessionStorage.setItem("sk_gov360_access_token", "valid-token");

    globalThis.fetch = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              system: "SK-GOV360",
              user: {
                id: "u1",
                full_name: "Dept Coordinator",
                username: "dept_coord",
                email: null,
                mobile: null,
                is_active: true,
                is_super_admin: false,
              },
              roles: ["Department Coordinator"],
              permissions: ["dashboard.view", "grievances.view"],
              scope_assignments_enabled: false,
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(JSON.stringify({ system: "SK-GOV360", status: "healthy", environment: "dev" }), {
            status: 200,
            headers: { "content-type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    });

    renderWithProviders(
      "/admin/users",
      <ProtectedRoute>
        <AppShell>
          <Routes>
            <Route
              path="/admin/users"
              element={
                <PermissionRoute permission="users.view">
                  <div>Secret Users Page</div>
                </PermissionRoute>
              }
            />
          </Routes>
        </AppShell>
      </ProtectedRoute>,
    );

    expect(await screen.findByText("Access Restricted")).toBeInTheDocument();
    expect(screen.queryByText("Secret Users Page")).not.toBeInTheDocument();

    // Grievances is visible, User Management is NOT in nav
    expect(screen.getByRole("link", { name: "Grievances" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "User Management" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Development Works" })).not.toBeInTheDocument();
  });

  it("blocks sensitive grievance contact/content calls unless explicit permissions are granted", async () => {
    window.sessionStorage.setItem("sk_gov360_access_token", "valid-token");

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              system: "SK-GOV360",
              user: {
                id: "u1",
                full_name: "Super Admin",
                username: "superadmin",
                email: null,
                mobile: null,
                is_active: true,
                is_super_admin: true,
              },
              roles: ["Super Admin"],
              // Notice: Super Admin does NOT have sensitive grievance permissions unless explicitly granted
              permissions: ["dashboard.view", "grievances.view", "grievances.manage"],
              scope_assignments_enabled: false,
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/grievances/grv-1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "grv-1",
              reference_code: "GRV-20261202-TEST0001",
              constituency_id: "c1",
              area_id: null,
              department_id: null,
              assigned_to_id: null,
              created_by_id: "u1",
              category: "water_supply",
              priority: "high",
              status: "submitted",
              language: "mr",
              channel: "office",
              created_at: "2026-12-02T09:00:00Z",
              updated_at: "2026-12-02T09:00:00Z",
              assigned_at: null,
              resolved_at: null,
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    });
    globalThis.fetch = fetchMock;

    renderWithProviders(
      "/grievances/grv-1",
      <Routes>
        <Route path="/grievances/:id" element={<GrievanceDetailPage />} />
      </Routes>,
    );

    expect(await screen.findByRole("heading", { name: "GRV-20261202-TEST0001" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /reveal contact/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /reveal narrative/i })).not.toBeInTheDocument();
    expect(screen.getByText(/grievances\.contact\.view/)).toBeInTheDocument();
    expect(screen.getByText(/grievances\.content\.view/)).toBeInTheDocument();

    await waitFor(() => {
      const calledUrls = fetchMock.mock.calls.map((c) => String(c[0]));
      expect(calledUrls.some((u) => u.includes("/contact"))).toBe(false);
      expect(calledUrls.some((u) => u.includes("/content"))).toBe(false);
    });
  });
});
