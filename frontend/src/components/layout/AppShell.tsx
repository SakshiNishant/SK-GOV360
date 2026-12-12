import {
  Activity,
  BarChart3,
  Bot,
  Building2,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FileText,
  Globe,
  Hammer,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Moon,
  Newspaper,
  MessageCircle,
  AlertTriangle,
  PenSquare,
  Search,
  Shield,
  ShieldCheck,
  Sun,
  User as UserIcon,
  Users,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type ComponentType, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { systemApi, type Language } from "../../api";
import { useAuth } from "../../auth/AuthContext";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";
import { Badge } from "../ui";

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  permission?: string;
  planned?: boolean;
  section: "main" | "intelligence" | "admin";
}

export function AppShell({ children }: { children: ReactNode }) {
  const { profile, logout, hasPermission } = useAuth();
  const { language, setLanguage, t } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [jumpQuery, setJumpQuery] = useState("");
  const [healthStatus, setHealthStatus] = useState<"checking" | "healthy" | "degraded">("checking");

  useEffect(() => {
    setMobileMenuOpen(false);
    setUserMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    systemApi
      .health()
      .then((res) => {
        if (active) setHealthStatus(res.status === "healthy" ? "healthy" : "degraded");
      })
      .catch(() => {
        if (active) setHealthStatus("degraded");
      });
    return () => {
      active = false;
    };
  }, []);

  const navItems = useMemo<NavItem[]>(() => {
    const all: NavItem[] = [
      { to: "/dashboard", label: t.nav.dashboard, icon: LayoutDashboard, section: "main" },
      { to: "/notification-preferences", label: t.nav.notificationPreferences, icon: MessageCircle, section: "main" },
      {
        to: "/constituencies",
        label: t.nav.constituency,
        icon: MapPin,
        permission: "constituency.view",
        section: "main",
      },
      {
        to: "/grievances",
        label: t.nav.grievances,
        icon: ClipboardList,
        permission: "grievances.view",
        section: "main",
      },
      {
        to: "/departments",
        label: t.nav.departments,
        icon: Building2,
        permission: "departments.view",
        section: "main",
      },
      {
        to: "/office-tasks",
        label: t.nav.officeTasks,
        icon: CheckSquare,
        permission: "office_tasks.view",
        section: "main",
      },
      {
        to: "/development-works",
        label: t.nav.developmentWorks,
        icon: Hammer,
        permission: "development.view",
        section: "main",
      },
      {
        to: "/documents",
        label: t.nav.documents,
        icon: FileText,
        permission: "documents.view",
        section: "main",
      },
      {
        to: "/ai-assistant",
        label: t.nav.aiAssistant,
        icon: Bot,
        permission: "ai.assistant.use",
        section: "intelligence",
      },
      {
        to: "/news-intelligence",
        label: t.nav.newsIntelligence,
        icon: Newspaper,
        permission: "news_monitoring.view",
        section: "intelligence",
      },
      {
        to: "/issues",
        label: t.nav.issues,
        icon: AlertTriangle,
        permission: "issues.view",
        section: "intelligence",
      },
      {
        to: "/content",
        label: t.nav.contentStudio,
        icon: PenSquare,
        permission: "content.view",
        section: "intelligence",
      },
      {
        to: "/reports-analytics",
        label: t.nav.reportsAnalytics,
        icon: BarChart3,
        permission: "reports.view",
        section: "intelligence",
      },
      {
        to: "/admin/users",
        label: t.nav.users,
        icon: Users,
        permission: "users.view",
        section: "admin",
      },
      {
        to: "/admin/roles",
        label: t.nav.roles,
        icon: Shield,
        permission: "roles.view",
        section: "admin",
      },
      {
        to: "/admin/scopes",
        label: t.nav.scopes,
        icon: ShieldCheck,
        permission: "access_scopes.view",
        section: "admin",
      },
      {
        to: "/admin/audit",
        label: t.nav.auditLogs,
        icon: Activity,
        permission: "audit.view",
        section: "admin",
      },
    ];
    return all.filter((item) => !item.permission || hasPermission(item.permission));
  }, [t, hasPermission]);

  const jumpMatches = useMemo(() => {
    const q = jumpQuery.trim().toLowerCase();
    if (!q) return [];
    return navItems.filter((item) => item.label.toLowerCase().includes(q));
  }, [jumpQuery, navItems]);

  const mainItems = navItems.filter((i) => i.section === "main");
  const intelItems = navItems.filter((i) => i.section === "intelligence");
  const adminItems = navItems.filter((i) => i.section === "admin");

  const renderNavGroup = (items: NavItem[], heading?: string) => {
    if (items.length === 0) return null;
    return (
      <div className="space-y-1">
        {heading && !sidebarCollapsed && (
          <p className="px-3 pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--sidebar-muted)]">
            {heading}
          </p>
        )}
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              title={sidebarCollapsed ? item.label : undefined}
              className={({ isActive }) =>
                `flex items-center justify-between gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-blue-600/20 text-white border border-blue-500/30"
                    : "text-[var(--sidebar-text)]/85 hover:bg-[var(--sidebar-active)] hover:text-white border border-transparent"
                }`
              }
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
              </span>
              {!sidebarCollapsed && item.planned && (
                <span className="rounded bg-slate-700/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                  {t.nav.plannedBadge}
                </span>
              )}
            </NavLink>
          );
        })}
      </div>
    );
  };

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-[var(--accent-primary)] focus:px-3 focus:py-2 focus:text-sm focus:text-white"
      >
        {t.app.skipToContent}
      </a>

      {/* Mobile sidebar backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/60 lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-800 bg-[var(--sidebar-bg)] text-[var(--sidebar-text)] transition-all duration-200 lg:static lg:translate-x-0 ${
          mobileMenuOpen ? "translate-x-0" : "-translate-x-full"
        } ${sidebarCollapsed ? "lg:w-16" : "w-64"}`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-3.5">
          <Link to="/dashboard" className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white shadow-xs">
              SK
            </div>
            {!sidebarCollapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-bold tracking-wide text-white">{t.app.name}</p>
                <p className="truncate text-[11px] text-[var(--sidebar-muted)]">
                  {t.app.constituencyTag}
                </p>
              </div>
            )}
          </Link>

          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden cursor-pointer"
            aria-label={t.common.close}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
          {renderNavGroup(mainItems)}
          {renderNavGroup(intelItems, t.nav.aiAssistant)}
          {renderNavGroup(adminItems, t.nav.administration)}
        </nav>

        <div className="hidden border-t border-slate-800 p-2.5 lg:flex lg:justify-end">
          <button
            type="button"
            onClick={() => setSidebarCollapsed((v) => !v)}
            aria-label={sidebarCollapsed ? t.app.expandSidebar : t.app.collapseSidebar}
            className="flex w-full items-center justify-center gap-2 rounded-lg px-2 py-1.5 text-xs text-[var(--sidebar-muted)] hover:bg-[var(--sidebar-active)] hover:text-white cursor-pointer"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <>
                <ChevronLeft className="h-4 w-4" />
                <span>{t.app.collapseSidebar}</span>
              </>
            )}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-3 backdrop-blur-xs sm:px-5">
          <div className="flex min-w-0 flex-1 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label={t.app.menu}
              className="rounded-lg border border-[var(--border-subtle)] p-2 text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] lg:hidden cursor-pointer"
            >
              <Menu className="h-4 w-4" />
            </button>

            {/* Quick module search */}
            <div className="relative hidden max-w-xs flex-1 sm:block">
              <Search
                className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={jumpQuery}
                onChange={(e) => setJumpQuery(e.target.value)}
                placeholder={t.app.quickJump}
                aria-label={t.app.quickJump}
                className="h-9 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] pr-3 pl-8 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent-primary)] focus:outline-none"
              />
              {jumpQuery.trim() && (
                <div className="absolute top-full left-0 z-40 mt-1 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1 shadow-lg">
                  {jumpMatches.length === 0 ? (
                    <p className="px-2.5 py-2 text-xs text-[var(--text-muted)]">
                      {t.app.noSearchMatches}
                    </p>
                  ) : (
                    jumpMatches.map((item) => (
                      <button
                        key={item.to}
                        type="button"
                        onClick={() => {
                          setJumpQuery("");
                          navigate(item.to);
                        }}
                        className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] cursor-pointer"
                      >
                        <item.icon className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                        <span>{item.label}</span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2.5">
            {/* System health pill */}
            <div className="hidden md:flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-xs">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthStatus === "healthy"
                    ? "bg-emerald-500"
                    : healthStatus === "degraded"
                      ? "bg-amber-500"
                      : "bg-slate-400"
                }`}
              />
              <span className="text-[var(--text-secondary)]">
                {healthStatus === "healthy"
                  ? t.app.healthy
                  : healthStatus === "degraded"
                    ? t.app.degraded
                    : t.app.checking}
              </span>
            </div>

            {/* Language Selector */}
            <div className="flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1">
              <Globe className="h-3.5 w-3.5 text-[var(--text-muted)]" aria-hidden="true" />
              <select
                aria-label={t.app.language}
                value={language}
                onChange={(e) => setLanguage(e.target.value as Language)}
                className="bg-transparent text-xs font-medium text-[var(--text-primary)] focus:outline-none cursor-pointer"
              >
                <option value="mr" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">
                  मराठी
                </option>
                <option value="hi" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">
                  हिन्दी
                </option>
                <option value="en" className="bg-[var(--bg-surface)] text-[var(--text-primary)]">
                  English
                </option>
              </select>
            </div>

            {/* Theme toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={t.app.switchTheme}
              title={theme === "light" ? t.app.themeDark : t.app.themeLight}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>

            {/* User Profile Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setUserMenuOpen((v) => !v)}
                aria-expanded={userMenuOpen}
                aria-haspopup="menu"
                className="flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-left hover:bg-[var(--bg-subtle)] cursor-pointer"
              >
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--accent-primary)] text-[11px] font-semibold text-white">
                  {profile?.user.full_name?.charAt(0)?.toUpperCase() ?? "U"}
                </div>
                <div className="hidden max-w-[140px] sm:block">
                  <p className="truncate text-xs font-semibold text-[var(--text-primary)]">
                    {profile?.user.full_name ?? profile?.user.username}
                  </p>
                  <p className="truncate text-[10px] text-[var(--text-muted)]">
                    {profile?.roles[0] ?? (profile?.user.is_super_admin ? t.app.superAdmin : "")}
                  </p>
                </div>
              </button>

              {userMenuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 z-40 mt-1.5 w-64 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2 shadow-lg"
                >
                  <div className="border-b border-[var(--border-subtle)] px-2.5 py-2">
                    <p className="text-xs font-semibold text-[var(--text-primary)]">
                      {profile?.user.full_name}
                    </p>
                    <p className="text-[11px] text-[var(--text-muted)]">@{profile?.user.username}</p>
                    {profile?.user.is_super_admin && (
                      <Badge tone="info" className="mt-1">
                        {t.app.superAdmin}
                      </Badge>
                    )}
                  </div>
                  <Link
                    to="/profile"
                    role="menuitem"
                    className="mt-1 flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                  >
                    <UserIcon className="h-3.5 w-3.5" />
                    <span>{t.app.profile}</span>
                  </Link>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => void logout()}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40 cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span>{t.app.logout}</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main id="main-content" className="mx-auto w-full max-w-[1440px] flex-1 p-3 sm:p-5 lg:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
