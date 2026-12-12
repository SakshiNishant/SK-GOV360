import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { I18nProvider } from "../i18n";
import { OfficeTaskDetailPage } from "../pages/OfficeTaskDetailPage";
import { ThemeProvider } from "../theme";

const initialTask = {
  id: "task-1",
  title: "Prepare ward review",
  description: "Collect department updates",
  constituency_id: "constituency-1",
  area_id: null,
  department_id: null,
  office_id: null,
  assigned_to_id: null,
  created_by_id: "user-1",
  priority: "normal",
  status: "open",
  due_at: null,
  completed_at: null,
  created_at: "2026-12-11T10:00:00Z",
  updated_at: "2026-12-11T10:00:00Z",
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("Office Task detail workflow", () => {
  beforeEach(() => {
    window.localStorage.setItem("sk_gov360_lang", "en");
  });

  afterEach(() => {
    window.sessionStorage.clear();
    vi.unstubAllGlobals();
  });

  it("loads scoped task histories and submits only an allowed next status", async () => {
    window.sessionStorage.setItem("sk_gov360_access_token", "valid-token");
    let task = { ...initialTask };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse({
          system: "SK-GOV360",
          user: {
            id: "user-1",
            full_name: "Office Manager",
            username: "office_manager",
            email: null,
            mobile: null,
            is_active: true,
            is_super_admin: false,
          },
          roles: ["PA / Office Manager"],
          permissions: ["office_tasks.view", "office_tasks.manage", "grievances.view"],
          scope_assignments_enabled: false,
        });
      }
      if (url.endsWith("/api/v1/office-tasks/task-1/follow-ups")) {
        return jsonResponse([]);
      }
      if (url.endsWith("/api/v1/office-tasks/task-1/grievances")) {
        return jsonResponse([]);
      }
      if (url.startsWith("/api/v1/grievances?")) {
        return jsonResponse([]);
      }
      if (url.endsWith("/api/v1/office-tasks/task-1/history")) {
        return jsonResponse([{
          id: "history-1",
          task_id: "task-1",
          actor_id: "user-1",
          from_status: null,
          to_status: "open",
          created_at: "2026-12-11T10:00:00Z",
        }]);
      }
      if (url.endsWith("/api/v1/office-tasks/task-1/assignment-history")) {
        return jsonResponse([]);
      }
      if (url.endsWith("/api/v1/office-tasks/task-1") && init?.method === "PATCH") {
        const payload = JSON.parse(String(init.body)) as { status?: string };
        task = { ...task, ...payload };
        return jsonResponse(task);
      }
      if (url.endsWith("/api/v1/office-tasks/task-1")) {
        return jsonResponse(task);
      }
      return jsonResponse({ detail: "Unexpected test request" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <ThemeProvider>
        <I18nProvider>
          <AuthProvider>
            <MemoryRouter initialEntries={["/office-tasks/task-1"]}>
              <Routes>
                <Route path="/office-tasks/:id" element={<OfficeTaskDetailPage />} />
              </Routes>
            </MemoryRouter>
          </AuthProvider>
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(await screen.findByRole("heading", { name: "Prepare ward review" })).toBeInTheDocument();
    expect(screen.getByText("Status History")).toBeInTheDocument();
    expect(screen.getByText("Assignment History")).toBeInTheDocument();
    expect(screen.getByText("Follow-up Schedule")).toBeInTheDocument();
    expect(screen.getByText(/No automatic escalation or notifications are sent/)).toBeInTheDocument();
    expect(screen.getByText("Linked Grievances")).toBeInTheDocument();
    expect(screen.getByText(/Only the case reference is linked/)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Status"), "in_progress");
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      const patchCall = fetchMock.mock.calls.find(
        ([url, init]) => String(url).endsWith("/api/v1/office-tasks/task-1") && init?.method === "PATCH",
      );
      expect(patchCall).toBeDefined();
      expect(JSON.parse(String(patchCall?.[1]?.body))).toMatchObject({ status: "in_progress" });
    });
    expect(await screen.findByText("In Progress", { selector: "span" })).toBeInTheDocument();
  });
});
