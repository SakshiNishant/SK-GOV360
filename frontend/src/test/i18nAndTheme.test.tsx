import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { I18nProvider, useI18n } from "../i18n";
import { LoginPage } from "../pages/LoginPage";
import { ThemeProvider } from "../theme";

describe("Multilingual (Marathi, Hindi, English) and Theme Switching", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    document.documentElement.classList.remove("dark");
  });

  it("switches across Marathi, Hindi, and English and updates document lang", async () => {
    render(
      <ThemeProvider>
        <I18nProvider>
          <AuthProvider>
            <MemoryRouter>
              <LoginPage />
            </MemoryRouter>
          </AuthProvider>
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(screen.getByText("SK-GOV360 मध्ये प्रवेश करा")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("mr");

    const user = userEvent.setup();
    const langSelect = screen.getByLabelText(/भाषा|Language/);

    await user.selectOptions(langSelect, "hi");
    expect(screen.getByText("SK-GOV360 में साइन इन करें")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("hi");
    expect(window.localStorage.getItem("sk_gov360_lang")).toBe("hi");

    await user.selectOptions(langSelect, "en");
    expect(screen.getByText("Sign in to SK-GOV360")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem("sk_gov360_lang")).toBe("en");
  });

  it("uses localized social-content labels in Marathi and Hindi", async () => {
    function Probe() {
      const { t, setLanguage } = useI18n();
      return <><span>{t.contentApproval.title}</span><button onClick={() => setLanguage("hi")}>Hindi</button></>;
    }
    render(<I18nProvider><Probe /></I18nProvider>);
    expect(screen.getByText("सोशल मीडिया सामग्री निर्मिती")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Hindi" }));
    expect(screen.getByText("सोशल मीडिया सामग्री स्टूडियो")).toBeInTheDocument();
  });

  it("never exposes question-mark placeholder runs anywhere in the Marathi or Hindi dictionary", async () => {
    function containsCorruptText(value: unknown): boolean {
      if (typeof value === "string") return /\?{3,}/.test(value);
      if (Array.isArray(value)) return value.some(containsCorruptText);
      if (value && typeof value === "object") {
        return Object.values(value as Record<string, unknown>).some(containsCorruptText);
      }
      return false;
    }

    function Probe() {
      const { t, setLanguage } = useI18n();
      return (
        <>
          <output data-testid="dictionary">{JSON.stringify(t)}</output>
          <button onClick={() => setLanguage("hi")}>Hindi</button>
          <button onClick={() => setLanguage("mr")}>Marathi</button>
        </>
      );
    }

    render(<I18nProvider><Probe /></I18nProvider>);
    expect(containsCorruptText(JSON.parse(screen.getByTestId("dictionary").textContent ?? "null"))).toBe(false);

    await userEvent.setup().click(screen.getByRole("button", { name: "Hindi" }));
    expect(containsCorruptText(JSON.parse(screen.getByTestId("dictionary").textContent ?? "null"))).toBe(false);

    await userEvent.setup().click(screen.getByRole("button", { name: "Marathi" }));
    expect(containsCorruptText(JSON.parse(screen.getByTestId("dictionary").textContent ?? "null"))).toBe(false);
  });

  it("toggles light and dark theme and persists preference", async () => {
    window.localStorage.setItem("sk_gov360_lang", "en");

    render(
      <ThemeProvider>
        <I18nProvider>
          <AuthProvider>
            <MemoryRouter>
              <LoginPage />
            </MemoryRouter>
          </AuthProvider>
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(document.documentElement.classList.contains("dark")).toBe(false);

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Switch theme" }));

    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(window.localStorage.getItem("sk_gov360_theme")).toBe("dark");

    await user.click(screen.getByRole("button", { name: "Switch theme" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(window.localStorage.getItem("sk_gov360_theme")).toBe("light");
  });
});
