"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Bookmark,
  History,
  Play,
  Search,
  Trash2,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { ApiError, api } from "@/lib/api";
import { formatLatency, formatTimestamp } from "@/lib/format";
import { SqlCodeBlock } from "@/lib/sql-highlight";
import type { HistoryItem, SavedQuery } from "@/lib/types";
import { AuthGate } from "@/components/auth-gate";
import {
  Badge,
  Button,
  CopyButton,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
  StatusPill,
} from "@/components/ui/primitives";

type TabId = "history" | "saved";

export default function HistoryPage() {
  const [tab, setTab] = useState<TabId>("history");
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [savedItems, setSavedItems] = useState<SavedQuery[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [hRes, sRes] = await Promise.all([
        api.getHistory({ status: statusFilter, search, limit: 100 }),
        api.getSavedQueries(),
      ]);
      setHistoryItems(hRes.items || []);
      setSavedItems(sRes.items || []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to load query history."
      );
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadHistory();
    }, 150);
    return () => window.clearTimeout(timer);
  }, [loadHistory]);

  const handleDeleteSaved = async (id: string) => {
    try {
      await api.deleteSavedQuery(id);
      setSavedItems((prev) => prev.filter((item) => item.id !== id));
      setConfirmDeleteId(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to delete saved query."
      );
    }
  };

  const visibleHistory = historyItems.filter((item) => {
    if (statusFilter !== "all" && item.status !== statusFilter) return false;
    const needle = search.trim().toLowerCase();
    if (!needle) return true;
    return (
      item.question.toLowerCase().includes(needle) ||
      (item.generated_sql || "").toLowerCase().includes(needle)
    );
  });

  return (
    <AuthGate>
      <PageHeader
        title="History & Saved Queries"
        description="Tenant-scoped execution history and reusable natural-language queries with generated SQL previews."
      />

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-md border border-[var(--danger)]/30 bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]"
        >
          {error}
        </div>
      )}

      {/* Tabs + Filters */}
      <div className="mb-4 flex flex-col gap-3 border-b border-[var(--border)] sm:flex-row sm:items-center sm:justify-between">
        <div role="tablist" aria-label="History sections" className="flex gap-1">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "history"}
            onClick={() => setTab("history")}
            className={cn(
              "inline-flex min-h-[44px] items-center gap-1.5 border-b-2 px-3 text-sm font-medium transition-colors duration-150",
              tab === "history"
                ? "border-[var(--accent)] text-[var(--accent)]"
                : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
            )}
          >
            <History className="h-4 w-4" aria-hidden="true" />
            <span>Execution History</span>
            <Badge tone="neutral" className="font-mono text-[10px] tabular-nums">
              {visibleHistory.length}
            </Badge>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "saved"}
            onClick={() => setTab("saved")}
            className={cn(
              "inline-flex min-h-[44px] items-center gap-1.5 border-b-2 px-3 text-sm font-medium transition-colors duration-150",
              tab === "saved"
                ? "border-[var(--accent)] text-[var(--accent)]"
                : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
            )}
          >
            <Bookmark className="h-4 w-4" aria-hidden="true" />
            <span>Saved Queries</span>
            <Badge tone="neutral" className="font-mono text-[10px] tabular-nums">
              {savedItems.length}
            </Badge>
          </button>
        </div>

        {tab === "history" && (
          <div className="flex flex-wrap items-center gap-2 pb-2 sm:pb-0">
            <div className="relative min-w-[180px] flex-1 sm:w-[240px]">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
                aria-hidden="true"
              />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search questions…"
                aria-label="Search history"
                className="pl-8"
              />
            </div>
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="verified">Verified</option>
              <option value="blocked">Blocked</option>
              <option value="needs_confirmation">Needs Confirmation</option>
              <option value="ambiguous">Ambiguous</option>
              <option value="error">Error</option>
            </Select>
          </div>
        )}
      </div>

      {loading ? (
        <div className="space-y-2.5">
          <Skeleton className="h-14" />
          <Skeleton className="h-14" />
          <Skeleton className="h-14" />
        </div>
      ) : tab === "history" ? (
        visibleHistory.length === 0 ? (
          <EmptyState
            icon={History}
            title="No matching history records"
            description="Run a query in the Query Workspace or clear active status/search filters."
            action={
              <Link
                href="/"
                className="inline-flex h-9 items-center rounded-md bg-[var(--accent)] px-3.5 text-sm font-medium text-[var(--accent-fg)]"
              >
                Open Query Workspace
              </Link>
            }
          />
        ) : (
          <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="bg-[var(--surface-muted)] text-xs font-semibold text-[var(--ink-muted)]">
                  <tr>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                      Timestamp
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                      Question
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                      Status
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5">
                      Provider
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5 text-right">
                      Rows
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5 text-right">
                      Latency
                    </th>
                    <th className="border-b border-[var(--border)] px-3.5 py-2.5 text-right">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {visibleHistory.map((item) => {
                    const expanded = expandedId === item.id;
                    return (
                      <React.Fragment key={item.id}>
                        <tr
                          onClick={() =>
                            setExpandedId(expanded ? null : item.id)
                          }
                          className="cursor-pointer transition-colors duration-100 hover:bg-[var(--surface-muted)]/60"
                        >
                          <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                            {formatTimestamp(item.created_at)}
                          </td>
                          <td className="max-w-[360px] truncate px-3.5 py-2.5 text-[13px] font-medium text-[var(--ink)]">
                            {item.question}
                          </td>
                          <td className="px-3.5 py-2.5">
                            <StatusPill status={item.status} />
                          </td>
                          <td className="px-3.5 py-2.5">
                            <Badge
                              tone={item.is_live_llm ? "safe" : "warn"}
                              className="text-[11px]"
                            >
                              {item.is_live_llm ? item.provider : "Demo"}
                            </Badge>
                          </td>
                          <td className="px-3.5 py-2.5 text-right font-mono text-xs tabular-nums text-[var(--ink)]">
                            {item.row_count}
                          </td>
                          <td className="px-3.5 py-2.5 text-right font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                            {formatLatency(item.total_ms)}
                          </td>
                          <td
                            className="px-3.5 py-2.5 text-right"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <Link
                              href={`/?history=${encodeURIComponent(item.id)}`}
                              className="inline-flex h-8 items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 text-xs font-medium text-[var(--ink)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--surface-muted)]"
                            >
                              <span>Inspect</span>
                              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                            </Link>
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="bg-[var(--surface-muted)]/40">
                            <td colSpan={7} className="p-4">
                              <div className="space-y-2">
                                <p className="text-xs text-[var(--ink)]">
                                  <span className="font-semibold">Prompt:</span>{" "}
                                  {item.question}
                                </p>
                                {item.blocked_reason && (
                                  <p className="text-xs text-[var(--danger)]">
                                    <span className="font-semibold">Blocked reason:</span>{" "}
                                    {item.blocked_reason}
                                  </p>
                                )}
                                {item.generated_sql && (
                                  <SqlCodeBlock
                                    code={item.generated_sql}
                                    label="Recorded SQL"
                                    maxHeightClass="max-h-[200px]"
                                  />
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
        )
      ) : savedItems.length === 0 ? (
        <EmptyState
          icon={Bookmark}
          title="No saved queries yet"
          description="Save verified queries from the Query Workspace to build a reusable team library."
        />
      ) : (
        <div className="space-y-3">
          {savedItems.map((saved) => (
            <div
              key={saved.id}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4"
            >
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <h2 className="text-sm font-semibold text-[var(--ink)]">
                    {saved.title}
                  </h2>
                  <p className="text-xs text-[var(--ink-muted)]">
                    {saved.question}
                  </p>
                  <p className="font-mono text-[11px] text-[var(--ink-muted)]">
                    Saved {formatTimestamp(saved.created_at)}
                  </p>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                  <Link
                    href={`/?run=${encodeURIComponent(saved.question)}`}
                    className="inline-flex h-8 items-center gap-1.5 rounded-md bg-[var(--accent)] px-3 text-xs font-medium text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
                  >
                    <Play className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Load in Workspace</span>
                  </Link>
                  {saved.sql && <CopyButton text={saved.sql} label="Copy SQL" />}
                  {confirmDeleteId === saved.id ? (
                    <>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => void handleDeleteSaved(saved.id)}
                      >
                        Confirm
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmDeleteId(null)}
                      >
                        Cancel
                      </Button>
                    </>
                  ) : (
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${saved.title}`}
                      onClick={() => setConfirmDeleteId(saved.id)}
                    >
                      <Trash2 className="h-4 w-4 text-[var(--danger)]" aria-hidden="true" />
                    </Button>
                  )}
                </div>
              </div>

              {saved.sql && (
                <div className="mt-3">
                  <SqlCodeBlock
                    code={saved.sql}
                    label="Saved SQL snapshot"
                    maxHeightClass="max-h-[160px]"
                  />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </AuthGate>
  );
}
