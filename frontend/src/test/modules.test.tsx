import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { DataTable, type ColumnDef } from "../components/ui";
import { I18nProvider } from "../i18n";
import { DashboardPage } from "../pages/DashboardPage";
import { DocumentsPage } from "../pages/DocumentsPage";
import { ThemeProvider } from "../theme";

describe("Dashboard Honest States & DataTable Rendering", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    window.localStorage.setItem("sk_gov360_lang", "en");
    window.sessionStorage.setItem("sk_gov360_access_token", "valid-token");
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("shows unavailable error state on dashboard card instead of fabricating zero when backend returns 500", async () => {
    globalThis.fetch = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              system: "SK-GOV360",
              user: {
                id: "u1",
                full_name: "PA Manager",
                username: "pa_mgr",
                email: null,
                mobile: null,
                is_active: true,
                is_super_admin: false,
              },
              roles: ["PA / Office Manager"],
              permissions: ["dashboard.view", "constituency.view", "office_tasks.view"],
              scope_assignments_enabled: false,
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/constituencies")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "c1",
                name: "Nandgaon",
                code: "NANDGAON_AC",
                district: "Nashik",
                state: "Maharashtra",
                description: null,
                is_active: true,
              },
            ]),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/office-tasks")) {
        return Promise.resolve(
          new Response(JSON.stringify({ detail: "Relation office_tasks does not exist" }), {
            status: 500,
            headers: { "content-type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    });

    render(
      <ThemeProvider>
        <I18nProvider>
          <AuthProvider>
            <MemoryRouter>
              <DashboardPage />
            </MemoryRouter>
          </AuthProvider>
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(await screen.findByText("Constituencies")).toBeInTheDocument();
    expect(await screen.findByText("1")).toBeInTheDocument();
    expect(await screen.findByText("Service Unavailable")).toBeInTheDocument();
  });

  it("renders DataTable rows and empty state properly", () => {
    interface Row {
      id: string;
      name: string;
    }
    const cols: ColumnDef<Row>[] = [{ key: "name", header: "Name", render: (r) => r.name }];

    const { rerender } = render(
      <I18nProvider>
        <DataTable columns={cols} rows={[]} rowKey={(r) => r.id} />
      </I18nProvider>,
    );
    expect(screen.getByText("No records found")).toBeInTheDocument();

    rerender(
      <I18nProvider>
        <DataTable columns={cols} rows={[{ id: "1", name: "Nandgaon" }]} rowKey={(r) => r.id} />
      </I18nProvider>,
    );
    expect(screen.getByText("Nandgaon")).toBeInTheDocument();
  });

  it("validates PDF/DOCX file type on DocumentsPage upload modal", async () => {
    globalThis.fetch = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              system: "SK-GOV360",
              user: {
                id: "u1",
                full_name: "Doc Manager",
                username: "doc_mgr",
                email: null,
                mobile: null,
                is_active: true,
                is_super_admin: true,
              },
              roles: ["Super Admin"],
              permissions: ["documents.view", "documents.manage"],
              scope_assignments_enabled: false,
            }),
            { status: 200, headers: { "content-type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/documents/")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], skip: 0, limit: 25 }), {
            status: 200,
            headers: { "content-type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    });

    render(
      <ThemeProvider>
        <I18nProvider>
          <AuthProvider>
            <MemoryRouter>
              <DocumentsPage />
            </MemoryRouter>
          </AuthProvider>
        </I18nProvider>
      </ThemeProvider>,
    );

    const user = userEvent.setup({ applyAccept: false });
    await user.click(await screen.findByRole("button", { name: /upload document/i }));
    expect(screen.getByText("Choose a PDF or DOCX file (max 25 MB)")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/document title/i), "Test Note");
    const fileInput = screen.getByLabelText(/document file/i) as HTMLInputElement;
    const badFile = new File(["hello"], "note.txt", { type: "text/plain" });
    await user.upload(fileInput, badFile);
    await user.click(screen.getAllByRole("button", { name: /upload document/i })[1]);

    expect(await screen.findByText("Only PDF and DOCX files are allowed.")).toBeInTheDocument();
  });
});
