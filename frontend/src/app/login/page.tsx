"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Database,
  Eye,
  KeyRound,
  Lock,
  Moon,
  Shield,
  ShieldCheck,
  Sun,
  UserCheck,
  Users,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { ApiError, api } from "@/lib/api";
import type { DemoAccount, TenantId, UserRole } from "@/lib/types";
import { useAuth } from "@/components/auth-provider";
import { useTheme } from "@/components/theme-provider";
import { Badge, Button, Input } from "@/components/ui/primitives";

const ROLE_DETAILS: Record<
  UserRole,
  {
    title: string;
    summary: string;
    restrictions: string;
    icon: React.ComponentType<{ className?: string }>;
  }
> = {
  admin: {
    title: "Admin",
    summary: "All 9 tables, export enabled, connections & full tenant audit",
    restrictions: "No column denials within active tenant",
    icon: ShieldCheck,
  },
  analyst: {
    title: "Analyst",
    summary: "All 9 tables, export enabled, own audit events",
    restrictions: "Masks salary, email, phone, card_last4",
    icon: UserCheck,
  },
  viewer: {
    title: "Viewer",
    summary: "6 operational tables, read-only view, no export",
    restrictions: "Blocks employees, customers, payments",
    icon: Eye,
  },
};

const PIPELINE_STAGES = [
  { label: "Prompt-injection scan", detail: "Flags overrides & smuggling" },
  { label: "Authorized schema filter", detail: "Role-scoped tables & columns" },
  { label: "SQLGlot AST validator", detail: "Single read-only SELECT only" },
  { label: "Tenant predicate rewrite", detail: "Parameterized scope injection" },
  { label: "Read-only DB authorizer", detail: "SQLite ro / Postgres RLS" },
];

export default function LoginPage() {
  const router = useRouter();
  const { user, login, demoLogin, isLiveLlm } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [selectedTenant, setSelectedTenant] = useState<TenantId>("acme_global");
  const [tenants, setTenants] = useState<string[]>([
    "acme_global",
    "nordic_retail",
  ]);
  const [demoEnabled, setDemoEnabled] = useState(true);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [demoRoleLoading, setDemoRoleLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      router.replace("/");
    }
  }, [user, router]);

  useEffect(() => {
    let active = true;
    api
      .getDemoAccounts()
      .then((res) => {
        if (!active) return;
        setDemoEnabled(res.enabled);
        if (res.tenants?.length) {
          setTenants(res.tenants);
          setSelectedTenant(res.tenants[0]);
        }
        setDemoAccounts(res.accounts || []);
      })
      .catch(() => {
        // Backend may have demo auth disabled or still starting
      });
    return () => {
      active = false;
    };
  }, []);

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      router.replace("/");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Sign-in failed. Verify credentials and try again."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoLogin = async (role: UserRole) => {
    setError(null);
    setDemoRoleLoading(role);
    try {
      await demoLogin(role, selectedTenant);
      router.replace("/");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Demo sign-in unavailable. Check backend status."
      );
    } finally {
      setDemoRoleLoading(null);
    }
  };

  const accountForRole = (role: UserRole) =>
    demoAccounts.find(
      (a) => a.role === role && a.tenant_id === selectedTenant
    ) || demoAccounts.find((a) => a.role === role);

  return (
    <div className="min-h-dvh bg-[var(--bg)] text-[var(--ink)] lg:grid lg:grid-cols-[minmax(420px,1.05fr)_minmax(420px,1fr)]">
      {/* Left Architecture Schematic */}
      <aside className="hidden flex-col justify-between border-r border-[var(--border)] bg-[var(--surface)] p-10 lg:flex">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[var(--accent)] text-[var(--accent-fg)]">
              <Shield className="h-4.5 w-4.5" aria-hidden="true" />
            </span>
            <span className="text-base font-semibold tracking-tight text-[var(--ink)]">
              SentinelSQL
            </span>
          </div>
          <Badge tone={isLiveLlm ? "safe" : "warn"}>
            {isLiveLlm ? "Live LLM" : "Demo Mode (Deterministic Engine)"}
          </Badge>
        </div>

        <div className="my-10 max-w-lg space-y-6">
          <div>
            <h1 className="text-2xl font-semibold leading-snug tracking-tight text-[var(--ink)]">
              Natural-language analytics behind deterministic SQL guardrails.
            </h1>
            <p className="mt-2.5 text-sm leading-relaxed text-[var(--ink-muted)]">
              The language model is never trusted as a security boundary. Every query passes AST allowlisting, column-level RBAC, tenant predicate injection, and read-only database authorization before returning rows.
            </p>
          </div>

          {/* Crisp Monochrome Pipeline Schematic */}
          <div className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-4">
            <div className="mb-3 flex items-center justify-between text-xs font-medium text-[var(--ink-muted)]">
              <span>Defense-in-Depth Execution Flow</span>
              <span className="font-mono text-[11px]">Fail-closed</span>
            </div>
            <ol className="space-y-2">
              {PIPELINE_STAGES.map((stage, idx) => (
                <li
                  key={stage.label}
                  className="flex items-center gap-3 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-2"
                >
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded bg-[var(--surface-muted)] font-mono text-[11px] font-medium tabular-nums text-[var(--ink-muted)]">
                    {idx + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-semibold text-[var(--ink)]">
                      {stage.label}
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {stage.detail}
                    </div>
                  </div>
                  <Lock className="h-3.5 w-3.5 shrink-0 text-[var(--safe)]" aria-hidden="true" />
                </li>
              ))}
            </ol>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 border-t border-[var(--border)] pt-5 text-xs text-[var(--ink-muted)]">
          <span className="inline-flex items-center gap-1.5">
            <Database className="h-3.5 w-3.5" aria-hidden="true" />
            9 synthetic tables (seed=42)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            2 isolated tenants
          </span>
          <span className="inline-flex items-center gap-1.5">
            <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
            HttpOnly JWT + CSRF
          </span>
        </div>
      </aside>

      {/* Right Sign-in Form */}
      <main className="flex flex-col justify-between p-6 sm:p-10">
        <div className="flex items-center justify-between lg:justify-end">
          <div className="flex items-center gap-2 lg:hidden">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-[var(--accent)] text-[var(--accent-fg)]">
              <Shield className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-sm font-semibold text-[var(--ink)]">
              SentinelSQL
            </span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label={
              theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
            }
          >
            {theme === "dark" ? (
              <Sun className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Moon className="h-4 w-4" aria-hidden="true" />
            )}
          </Button>
        </div>

        <div className="mx-auto my-8 w-full max-w-[440px] space-y-6">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
              Sign in to SentinelSQL
            </h2>
            <p className="mt-1 text-sm text-[var(--ink-muted)]">
              Use your workspace credentials or choose a synthetic demo account to inspect RBAC enforcement.
            </p>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-md border border-[var(--danger)]/30 bg-[var(--danger-soft)] px-3 py-2.5 text-sm text-[var(--danger)]"
            >
              {error}
            </div>
          )}

          {/* Email / Password Form */}
          <form onSubmit={handlePasswordSubmit} className="space-y-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor="login-email"
                className="block text-xs font-medium text-[var(--ink)]"
              >
                Email address
              </label>
              <Input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="login-password"
                className="block text-xs font-medium text-[var(--ink)]"
              >
                Password
              </label>
              <Input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              loading={submitting}
              disabled={demoRoleLoading !== null}
            >
              <span>Sign in</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </form>

          {/* 1-Click Demo Accounts Selector */}
          {demoEnabled && (
            <div className="space-y-3 border-t border-[var(--border)] pt-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[var(--ink)]">
                  Demo Accounts
                </h3>
                <div
                  role="group"
                  aria-label="Select demo tenant"
                  className="inline-flex rounded-md border border-[var(--border)] bg-[var(--surface-muted)] p-0.5"
                >
                  {tenants.map((tenant) => {
                    const active = selectedTenant === tenant;
                    return (
                      <button
                        key={tenant}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedTenant(tenant)}
                        className={cn(
                          "rounded px-2.5 py-1 font-mono text-[11px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]",
                          active
                            ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                            : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                        )}
                      >
                        {tenant}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2">
                {(["admin", "analyst", "viewer"] as UserRole[]).map((role) => {
                  const meta = ROLE_DETAILS[role];
                  const Icon = meta.icon;
                  const acct = accountForRole(role);
                  const busy = demoRoleLoading === role;

                  return (
                    <button
                      key={role}
                      type="button"
                      disabled={submitting || demoRoleLoading !== null}
                      onClick={() => void handleDemoLogin(role)}
                      className="flex min-h-[56px] w-full items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-left transition-colors duration-150 hover:border-[var(--accent)]/50 hover:bg-[var(--accent-soft)]/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] disabled:opacity-60"
                    >
                      <div className="flex min-w-0 items-start gap-3">
                        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface-muted)] text-[var(--accent)]">
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-[var(--ink)]">
                              {meta.title}
                            </span>
                            {acct?.email && (
                              <span className="truncate font-mono text-[11px] text-[var(--ink-muted)]">
                                {acct.email}
                              </span>
                            )}
                          </div>
                          <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                            {meta.summary}
                          </p>
                          <p className="mt-0.5 text-[11px] text-[var(--ink-muted)]">
                            {meta.restrictions}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 text-xs font-medium text-[var(--accent)]">
                        {busy ? "Signing in…" : "Enter"}
                      </span>
                    </button>
                  );
                })}
              </div>
              <p className="text-[11px] text-[var(--ink-muted)]">
                Demo login issues a real HttpOnly session cookie and CSRF token via{" "}
                <span className="font-mono">POST /api/v1/auth/demo-login</span>. No passwords are stored in client code.
              </p>
            </div>
          )}
        </div>

        <footer className="text-center text-xs text-[var(--ink-muted)] lg:text-left">
          SentinelSQL — Same-origin API proxy with read-only database enforcement.
        </footer>
      </main>
    </div>
  );
}
