"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Info,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import type { AuditEvent } from "@/lib/types";
import { AuthGate } from "@/components/auth-gate";
import {
  Badge,
  Button,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui/primitives";

function severityTone(
  severity: string
): "neutral" | "accent" | "safe" | "warn" | "danger" {
  const s = severity.toLowerCase();
  if (s === "critical" || s === "high" || s === "error") return "danger";
  if (s === "warning" || s === "warn" || s === "medium") return "warn";
  return "neutral";
}

export default function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [scope, setScope] = useState<string>("self");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [eventType, setEventType] = useState("all");
  const [severity, setSeverity] = useState("all");
  const [search, setSearch] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const loadAudit = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAudit({
        event_type: eventType,
        severity,
        limit: 150,
      });
      setEvents(res.items || []);
      setScope(res.scope || "self");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to load audit events."
      );
    } finally {
      setLoading(false);
    }
  }, [eventType, severity]);

  useEffect(() => {
    let active = true;
    api
      .getAudit({ event_type: eventType, severity, limit: 150 })
      .then((res) => {
        if (!active) return;
        setEvents(res.items || []);
        setScope(res.scope || "self");
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiError ? err.detail : "Failed to load audit events."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [eventType, severity]);

  const eventTypes = useMemo(() => {
    const set = new Set<string>();
    for (const ev of events) {
      if (ev.event_type) set.add(ev.event_type);
    }
    return Array.from(set).sort();
  }, [events]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return events;
    return events.filter(
      (ev) =>
        ev.details.toLowerCase().includes(needle) ||
        ev.action.toLowerCase().includes(needle) ||
        ev.event_type.toLowerCase().includes(needle) ||
        (ev.actor_email || "").toLowerCase().includes(needle)
    );
  }, [events, search]);

  return (
    <AuthGate>
      <PageHeader
        title="Security Audit Log"
        description="Structured, secret-redacted trail of authentication, AST blocks, prompt-injection detections, RBAC denials, exports, and connection changes."
        actions={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void loadAudit()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </Button>
        }
      />

      {/* Scope Banner */}
      <div className="mb-4 flex items-center gap-2.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-xs text-[var(--ink)]">
        {scope === "tenant" ? (
          <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--accent)]" aria-hidden="true" />
        ) : (
          <Info className="h-4 w-4 shrink-0 text-[var(--ink-muted)]" aria-hidden="true" />
        )}
        <span>
          {scope === "tenant" ? (
            <>
              <strong>Tenant-wide audit scope (Admin):</strong> viewing all recorded security events inside your active tenant.
            </>
          ) : (
            <>
              <strong>Personal audit scope:</strong> viewing only events initiated by your account. Sign in as <span className="font-mono">admin</span> to inspect tenant-wide security logs.
            </>
          )}
        </span>
      </div>

      {/* Filters */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1 max-w-[320px]">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
            aria-hidden="true"
          />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter details, actor, or action…"
            aria-label="Search audit events"
            className="pl-8"
          />
        </div>
        <Select
          aria-label="Filter by event type"
          value={eventType}
          onChange={(e) => setEventType(e.target.value)}
        >
          <option value="all">All event types</option>
          {eventTypes.map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Filter by severity"
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
        >
          <option value="all">All severities</option>
          <option value="info">Info</option>
          <option value="warning">Warning</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </Select>
        <Badge tone="neutral" className="font-mono tabular-nums">
          {filtered.length} event{filtered.length === 1 ? "" : "s"}
        </Badge>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-[var(--danger)]/30 bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2">
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No audit events match"
          description="Security events appear here as you run queries, test adversarial prompts, or modify connections."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-[var(--surface-muted)] font-semibold text-[var(--ink-muted)]">
                <tr>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Timestamp
                  </th>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Event Type
                  </th>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Severity
                  </th>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Actor / Role
                  </th>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Outcome
                  </th>
                  <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                    Redacted Details
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {filtered.map((ev) => {
                  const expanded = expandedId === ev.id;
                  return (
                    <React.Fragment key={ev.id}>
                      <tr
                        onClick={() => setExpandedId(expanded ? null : ev.id)}
                        className="cursor-pointer transition-colors duration-100 hover:bg-[var(--surface-muted)]/60"
                      >
                        <td className="whitespace-nowrap px-3.5 py-2.5 font-mono tabular-nums text-[var(--ink-muted)]">
                          {formatTimestamp(ev.created_at)}
                        </td>
                        <td className="whitespace-nowrap px-3.5 py-2.5 font-mono font-medium text-[var(--ink)]">
                          {ev.event_type}
                        </td>
                        <td className="px-3.5 py-2.5">
                          <Badge tone={severityTone(ev.severity)} className="capitalize">
                            {ev.severity}
                          </Badge>
                        </td>
                        <td className="whitespace-nowrap px-3.5 py-2.5 text-[var(--ink)]">
                          <span className="font-mono">{ev.actor_email || "system"}</span>
                          {ev.role && (
                            <span className="ml-1.5 text-[var(--ink-muted)]">
                              ({ev.role})
                            </span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-3.5 py-2.5 font-medium text-[var(--ink)]">
                          {ev.outcome}
                        </td>
                        <td className="max-w-[360px] truncate px-3.5 py-2.5 text-[var(--ink-muted)]">
                          {ev.details}
                        </td>
                      </tr>
                      {expanded && (
                        <tr className="bg-[var(--surface-muted)]/40">
                          <td colSpan={6} className="p-3.5">
                            <div className="space-y-2">
                              <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-[var(--ink-muted)]">
                                <span>ID: {ev.id}</span>
                                <span>Tenant: {ev.tenant_id || "—"}</span>
                                <span>Action: {ev.action}</span>
                              </div>
                              <p className="text-xs text-[var(--ink)]">
                                {ev.details}
                              </p>
                              {ev.metadata && Object.keys(ev.metadata).length > 0 && (
                                <pre className="max-h-[200px] overflow-auto rounded-md border border-[var(--border)] bg-[var(--surface)] p-2.5 font-mono text-[11px] text-[var(--ink)]">
                                  {JSON.stringify(ev.metadata, null, 2)}
                                </pre>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AuthGate>
  );
}
