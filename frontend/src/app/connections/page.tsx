"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  Lock,
  Plus,
  ShieldCheck,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatLatency, formatTimestamp } from "@/lib/format";
import type {
  ConnectionSummary,
  ConnectionTestResult,
  DbDialect,
} from "@/lib/types";
import { useAuth } from "@/components/auth-provider";
import { AuthGate } from "@/components/auth-gate";
import {
  Badge,
  Button,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
  Textarea,
} from "@/components/ui/primitives";

export default function ConnectionsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin" || Boolean(user?.permissions?.can_manage_connections);

  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showAddForm, setShowAddForm] = useState(false);
  const [name, setName] = useState("");
  const [dialect, setDialect] = useState<DbDialect>("postgresql");
  const [dsn, setDsn] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, ConnectionTestResult>>({});
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadConnections = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getConnections();
      setConnections(data);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to load database connections."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadConnections();
  }, [loadConnections]);

  const handleTest = async (id: string) => {
    setTestingId(id);
    setError(null);
    try {
      const res = await api.testConnection(id);
      setTestResults((prev) => ({ ...prev, [id]: res }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [id]: {
          ok: false,
          status: "error",
          latency_ms: 0,
          message: err instanceof ApiError ? err.detail : "Connection test failed.",
        },
      }));
    } finally {
      setTestingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await api.createConnection({
        name: name.trim(),
        dialect,
        dsn: dsn.trim(),
        description: description.trim() || undefined,
      });
      setName("");
      setDsn("");
      setDescription("");
      setShowAddForm(false);
      await loadConnections();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Could not add connection."
      );
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    setError(null);
    try {
      await api.deleteConnection(id);
      setConfirmDeleteId(null);
      await loadConnections();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Could not delete connection."
      );
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <AuthGate>
      <PageHeader
        title="Database Connections"
        description="Read-only analytics targets managed with Fernet-encrypted credentials and SSRF host validation. Raw DSN secrets are never returned to the browser."
        actions={
          isAdmin ? (
            <Button
              variant={showAddForm ? "secondary" : "primary"}
              size="sm"
              onClick={() => setShowAddForm((v) => !v)}
            >
              {showAddForm ? (
                <>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Close form</span>
                </>
              ) : (
                <>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Add connection</span>
                </>
              )}
            </Button>
          ) : (
            <Badge tone="neutral">
              <Lock className="h-3 w-3" aria-hidden="true" />
              <span>Admin required to modify</span>
            </Badge>
          )
        }
      />

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-[var(--danger)]/30 bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]"
        >
          {error}
        </div>
      )}

      {/* Admin Inline Add Connection Form */}
      {isAdmin && showAddForm && (
        <form
          onSubmit={handleCreate}
          className="mb-5 space-y-4 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[var(--ink)]">
              Register Read-Only Connection
            </h2>
            <Badge tone="accent">Fernet encrypted at rest</Badge>
          </div>

          <div className="rounded-md border border-[var(--warn)]/30 bg-[var(--warn-soft)]/50 px-3 py-2 text-xs text-[var(--ink)]">
            <strong>SSRF policy:</strong> Hosts are validated against{" "}
            <span className="font-mono">ALLOWED_DB_HOSTS</span>. Link-local metadata IPs (
            <span className="font-mono">169.254.0.0/16</span>) and unapproved private/loopback addresses are rejected fail-closed.
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="conn-name" className="block text-xs font-medium text-[var(--ink)]">
                Connection name
              </label>
              <Input
                id="conn-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="warehouse-prod-ro"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="conn-dialect" className="block text-xs font-medium text-[var(--ink)]">
                Dialect
              </label>
              <Select
                id="conn-dialect"
                value={dialect}
                onChange={(e) => setDialect(e.target.value as DbDialect)}
                className="w-full"
              >
                <option value="postgresql">PostgreSQL (recommended for RLS)</option>
                <option value="mysql">MySQL (read-only user)</option>
              </Select>
              <p className="text-[11px] text-[var(--ink-muted)]">
                Local SQLite demo database is pre-attached automatically.
              </p>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="conn-dsn" className="block text-xs font-medium text-[var(--ink)]">
              Connection DSN
            </label>
            <Input
              id="conn-dsn"
              type="password"
              required
              value={dsn}
              onChange={(e) => setDsn(e.target.value)}
              placeholder={
                dialect === "postgresql"
                  ? "postgresql+asyncpg://readonly_user@db.internal:5432/analytics"
                  : "mysql+aiomysql://readonly_user@db.internal:3306/analytics"
              }
              autoComplete="off"
              className="font-mono text-xs"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="conn-desc" className="block text-xs font-medium text-[var(--ink)]">
              Description (optional)
            </label>
            <Textarea
              id="conn-desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Read-only replica for executive reporting"
            />
          </div>

          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowAddForm(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" loading={creating}>
              Save connection
            </Button>
          </div>
        </form>
      )}

      {/* Connection List */}
      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : connections.length === 0 ? (
        <EmptyState
          icon={Database}
          title="No database connections found"
          description="Ask an administrator to register a read-only analytics database."
        />
      ) : (
        <div className="space-y-3">
          {connections.map((conn) => {
            const testResult = testResults[conn.id];
            const isTesting = testingId === conn.id;
            const confirmingDelete = confirmDeleteId === conn.id;

            return (
              <div
                key={conn.id}
                className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-mono text-sm font-semibold text-[var(--ink)]">
                        {conn.name}
                      </h2>
                      <Badge tone="neutral" className="font-mono uppercase">
                        {conn.dialect}
                      </Badge>
                      {conn.is_read_only && (
                        <Badge tone="safe">
                          <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                          Read-only
                        </Badge>
                      )}
                      {conn.is_demo && <Badge tone="warn">Demo DB</Badge>}
                    </div>
                    {conn.description && (
                      <p className="text-xs text-[var(--ink-muted)]">
                        {conn.description}
                      </p>
                    )}
                    <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-[var(--ink-muted)]">
                      <span>ID: {conn.id}</span>
                      {conn.host_hint && <span>Host: {conn.host_hint}</span>}
                      {conn.last_tested_at && (
                        <span>Last tested: {formatTimestamp(conn.last_tested_at)}</span>
                      )}
                    </div>
                  </div>

                  {isAdmin && (
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        loading={isTesting}
                        onClick={() => void handleTest(conn.id)}
                      >
                        <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Test connection</span>
                      </Button>

                      {!conn.is_demo && (
                        confirmingDelete ? (
                          <div className="flex items-center gap-1.5">
                            <Button
                              variant="danger"
                              size="sm"
                              loading={deletingId === conn.id}
                              onClick={() => void handleDelete(conn.id)}
                            >
                              Confirm delete
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => setConfirmDeleteId(null)}
                            >
                              Cancel
                            </Button>
                          </div>
                        ) : (
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label={`Delete ${conn.name}`}
                            onClick={() => setConfirmDeleteId(conn.id)}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-[var(--danger)]" aria-hidden="true" />
                            <span className="text-[var(--danger)]">Delete</span>
                          </Button>
                        )
                      )}
                    </div>
                  )}
                </div>

                {testResult && (
                  <div
                    role="status"
                    className={
                      testResult.ok
                        ? "mt-3 flex flex-wrap items-center gap-2 rounded-md border border-[var(--safe)]/25 bg-[var(--safe-soft)]/60 px-3 py-2 text-xs text-[var(--safe)]"
                        : "mt-3 flex flex-wrap items-center gap-2 rounded-md border border-[var(--danger)]/25 bg-[var(--danger-soft)]/60 px-3 py-2 text-xs text-[var(--danger)]"
                    }
                  >
                    {testResult.ok ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    )}
                    <span className="font-medium">{testResult.message}</span>
                    {testResult.ok && (
                      <span className="font-mono tabular-nums">
                        ({formatLatency(testResult.latency_ms)}
                        {typeof testResult.table_count === "number"
                          ? `, ${testResult.table_count} tables`
                          : ""}
                        )
                      </span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </AuthGate>
  );
}
