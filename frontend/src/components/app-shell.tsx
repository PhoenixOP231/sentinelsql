"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Building2,
  ChevronDown,
  Database,
  History,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PlugZap,
  Shield,
  ShieldCheck,
  Sun,
  TerminalSquare,
  X,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { useAuth } from "./auth-provider";
import { useTheme } from "./theme-provider";
import { Badge, Button } from "./ui/primitives";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Query Workspace", icon: TerminalSquare },
  { href: "/schema", label: "Schema Explorer", icon: Database },
  { href: "/connections", label: "Connections", icon: PlugZap },
  { href: "/history", label: "History & Saved", icon: History },
  { href: "/audit", label: "Security Audit", icon: ShieldCheck },
  { href: "/metrics", label: "Metrics & Cost", icon: Activity },
];

const DEMO_ROLES = [
  { role: "admin", label: "Admin" },
  { role: "analyst", label: "Analyst" },
  { role: "viewer", label: "Viewer" },
] as const;

const DEMO_TENANTS = ["acme_global", "nordic_retail"] as const;

export function AppShell({
  children,
  activeConnectionName,
  fullBleed = false,
}: {
  children: React.ReactNode;
  activeConnectionName?: string;
  fullBleed?: boolean;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, isLiveLlm, activeProvider, demoAuthEnabled, demoLogin, logout } =
    useAuth();
  const { theme, toggleTheme } = useTheme();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [switching, setSwitching] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onDocClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  const handleSignOut = async () => {
    setMenuOpen(false);
    await logout();
    router.push("/login");
  };

  const handleQuickSwitch = async (role: string, tenantId: string) => {
    setSwitching(true);
    try {
      await demoLogin(role, tenantId);
      setMenuOpen(false);
      router.refresh();
    } finally {
      setSwitching(false);
    }
  };

  const roleTone =
    user?.role === "admin"
      ? "accent"
      : user?.role === "analyst"
        ? "safe"
        : "neutral";

  const sidebarContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col">
      <div
        className={cn(
          "flex h-14 shrink-0 items-center border-b border-[var(--border)] px-3",
          collapsed && !isMobile ? "justify-center" : "justify-between"
        )}
      >
        <Link
          href="/"
          className="flex min-w-0 items-center gap-2.5 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
          aria-label="SentinelSQL Home"
        >
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[var(--accent)] text-[var(--accent-fg)]">
            <Shield className="h-4 w-4" aria-hidden="true" />
          </span>
          {(!collapsed || isMobile) && (
            <span className="truncate text-sm font-semibold tracking-tight text-[var(--ink)]">
              SentinelSQL
            </span>
          )}
        </Link>
        {isMobile ? (
          <Button
            variant="ghost"
            size="icon"
            aria-label="Close navigation menu"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-4 w-4" />
          </Button>
        ) : !collapsed ? (
          <button
            type="button"
            onClick={() => setCollapsed(true)}
            aria-label="Collapse sidebar"
            className="flex h-7 w-7 items-center justify-center rounded-md text-[var(--ink-muted)] transition-colors duration-150 hover:bg-[var(--surface-muted)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        ) : null}
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 p-2">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              title={collapsed && !isMobile ? item.label : undefined}
              className={cn(
                "flex min-h-[44px] items-center gap-2.5 rounded-md border px-2.5 text-sm font-medium transition-colors duration-150 sm:min-h-[36px]",
                collapsed && !isMobile && "justify-center px-0",
                active
                  ? "border-[var(--accent)]/25 bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-transparent text-[var(--ink-muted)] hover:bg-[var(--surface-muted)] hover:text-[var(--ink)]"
              )}
              aria-current={active ? "page" : undefined}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              {(!collapsed || isMobile) && (
                <span className="truncate">{item.label}</span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="shrink-0 border-t border-[var(--border)] p-2">
        {collapsed && !isMobile ? (
          <button
            type="button"
            onClick={() => setCollapsed(false)}
            aria-label="Expand sidebar"
            className="flex h-9 w-full items-center justify-center rounded-md text-[var(--ink-muted)] transition-colors duration-150 hover:bg-[var(--surface-muted)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        ) : (
          <div className="rounded-md border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-2 text-xs">
            <div className="flex items-center gap-1.5 font-medium text-[var(--ink)]">
              <ShieldCheck className="h-3.5 w-3.5 text-[var(--safe)]" aria-hidden="true" />
              <span>Read-only guardrails active</span>
            </div>
            <p className="mt-0.5 text-[11px] text-[var(--ink-muted)]">
              AST validation · Tenant rewrite
            </p>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex min-h-dvh bg-[var(--bg)] text-[var(--ink)]">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-[var(--border)] bg-[var(--surface)] transition-[width] duration-200 ease-[var(--ease-operate)] lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col",
          collapsed ? "w-[60px]" : "w-[232px]"
        )}
      >
        {sidebarContent(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation drawer"
        >
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-[264px] flex-col border-r border-[var(--border)] bg-[var(--surface)]">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact Top Bar */}
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--surface)] px-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-2">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-4 w-4" />
            </Button>

            <Badge tone="neutral" className="hidden font-mono sm:inline-flex">
              <Database className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span className="max-w-[160px] truncate">
                {activeConnectionName || "demo-analytics"}
              </span>
            </Badge>

            {user && (
              <Badge tone="neutral" className="hidden md:inline-flex">
                <Building2 className="h-3 w-3 shrink-0" aria-hidden="true" />
                <span className="font-mono">{user.tenant_id}</span>
              </Badge>
            )}

            {user && (
              <Badge tone={roleTone} className="capitalize">
                {user.role}
              </Badge>
            )}
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <Badge
              tone={isLiveLlm ? "safe" : "warn"}
              className="whitespace-nowrap"
              title={
                isLiveLlm
                  ? `Connected to live LLM provider: ${activeProvider}`
                  : "No live external LLM key configured. Queries use the deterministic SQL engine."
              }
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  isLiveLlm ? "bg-[var(--safe)]" : "bg-[var(--warn)]"
                )}
                aria-hidden="true"
              />
              <span className="hidden sm:inline">
                {isLiveLlm
                  ? `Live LLM (${activeProvider})`
                  : "Demo Mode (Deterministic Engine)"}
              </span>
              <span className="sm:hidden">{isLiveLlm ? "Live" : "Demo"}</span>
            </Badge>

            <Button
              variant="ghost"
              size="icon"
              onClick={toggleTheme}
              aria-label={
                theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
              }
              title={theme === "dark" ? "Light mode" : "Dark mode"}
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>

            {user && (
              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  onClick={() => setMenuOpen((v) => !v)}
                  aria-expanded={menuOpen}
                  aria-haspopup="menu"
                  aria-label="User menu"
                  className="inline-flex h-11 items-center gap-2 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 text-sm font-medium text-[var(--ink)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--surface-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] sm:h-9"
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded bg-[var(--accent-soft)] text-[11px] font-semibold text-[var(--accent)]">
                    {(user.display_name || user.email).slice(0, 1).toUpperCase()}
                  </span>
                  <span className="hidden max-w-[120px] truncate md:inline">
                    {user.display_name}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                </button>

                {menuOpen && (
                  <div
                    role="menu"
                    className="fixed right-3 top-[60px] z-50 w-[264px] rounded-lg border border-[var(--border)] bg-[var(--surface)] p-1.5 sm:right-4"
                    style={{ boxShadow: "var(--shadow-popover)" }}
                  >
                    <div className="border-b border-[var(--border)] px-2.5 py-2">
                      <p className="truncate text-sm font-medium text-[var(--ink)]">
                        {user.display_name}
                      </p>
                      <p className="truncate font-mono text-xs text-[var(--ink-muted)]">
                        {user.email}
                      </p>
                    </div>

                    {demoAuthEnabled && (
                      <div className="border-b border-[var(--border)] px-2 py-2">
                        <p className="mb-1.5 px-0.5 text-[11px] font-medium text-[var(--ink-muted)]">
                          Switch demo role / tenant
                        </p>
                        <div className="space-y-1">
                          {DEMO_TENANTS.map((tenant) => (
                            <div
                              key={tenant}
                              className="flex items-center justify-between gap-1"
                            >
                              <span className="truncate pl-0.5 font-mono text-[11px] text-[var(--ink-muted)]">
                                {tenant}
                              </span>
                              <div className="flex gap-1">
                                {DEMO_ROLES.map(({ role, label }) => {
                                  const isCurrent =
                                    user.role === role &&
                                    user.tenant_id === tenant;
                                  return (
                                    <button
                                      key={`${tenant}-${role}`}
                                      type="button"
                                      disabled={switching || isCurrent}
                                      onClick={() =>
                                        void handleQuickSwitch(role, tenant)
                                      }
                                      className={cn(
                                        "rounded border px-1.5 py-0.5 text-[11px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]",
                                        isCurrent
                                          ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                                          : "border-[var(--border)] text-[var(--ink-muted)] hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
                                      )}
                                    >
                                      {label}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => void handleSignOut()}
                      className="mt-1 flex min-h-[40px] w-full items-center gap-2 rounded-md px-2.5 text-sm font-medium text-[var(--danger)] transition-colors duration-150 hover:bg-[var(--danger-soft)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--danger)] sm:min-h-[34px]"
                    >
                      <LogOut className="h-4 w-4" aria-hidden="true" />
                      <span>Sign out</span>
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        {/* Page Body */}
        <main
          className={cn(
            "min-w-0 flex-1",
            fullBleed ? "flex flex-col" : "mx-auto w-full max-w-[1440px] p-4 sm:p-6"
          )}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
