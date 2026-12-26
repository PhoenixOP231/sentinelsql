"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Columns3,
  Gauge,
  MinusCircle,
  ShieldAlert,
  Table2,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { SqlCodeBlock } from "@/lib/sql-highlight";
import type { CheckStatus, CostEstimate, ValidationReport } from "@/lib/types";
import { Badge, CostBadge } from "@/components/ui/primitives";

export interface SqlAstPanelProps {
  generatedSql?: string | null;
  executedSql?: string | null;
  dialect?: string;
  validation: ValidationReport;
  cost: CostEstimate;
}

const CHECK_ICON: Record<
  CheckStatus,
  { icon: React.ComponentType<{ className?: string }>; color: string; label: string }
> = {
  passed: { icon: CheckCircle2, color: "text-[var(--safe)]", label: "Passed" },
  warning: { icon: AlertTriangle, color: "text-[var(--warn)]", label: "Warning" },
  blocked: { icon: ShieldAlert, color: "text-[var(--danger)]", label: "Blocked" },
  skipped: { icon: MinusCircle, color: "text-[var(--ink-muted)]", label: "Skipped" },
};

export function SqlAstPanel({
  generatedSql,
  executedSql,
  dialect,
  validation,
  cost,
}: SqlAstPanelProps) {
  const [viewMode, setViewMode] = useState<"executed" | "original" | "split">(
    executedSql && generatedSql && executedSql !== generatedSql
      ? "split"
      : "executed"
  );

  const hasDiff =
    Boolean(generatedSql) && Boolean(executedSql) && generatedSql !== executedSql;
  const clampedCost = Math.max(0, Math.min(100, Math.round(cost.score || 0)));

  return (
    <div className="space-y-4">
      {/* SQL Viewer Controls */}
      {generatedSql || executedSql ? (
        <div className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div
                role="group"
                aria-label="SQL view mode"
                className="inline-flex rounded-md border border-[var(--border)] bg-[var(--surface-muted)] p-0.5"
              >
                <button
                  type="button"
                  aria-pressed={viewMode === "executed"}
                  onClick={() => setViewMode("executed")}
                  className={cn(
                    "rounded px-2.5 py-1 text-xs font-medium transition-colors duration-150",
                    viewMode === "executed"
                      ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                      : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  )}
                >
                  Executed (Rewritten)
                </button>
                <button
                  type="button"
                  aria-pressed={viewMode === "original"}
                  onClick={() => setViewMode("original")}
                  className={cn(
                    "rounded px-2.5 py-1 text-xs font-medium transition-colors duration-150",
                    viewMode === "original"
                      ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                      : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  )}
                >
                  Original Generated
                </button>
                {hasDiff && (
                  <button
                    type="button"
                    aria-pressed={viewMode === "split"}
                    onClick={() => setViewMode("split")}
                    className={cn(
                      "rounded px-2.5 py-1 text-xs font-medium transition-colors duration-150",
                      viewMode === "split"
                        ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                        : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    )}
                  >
                    Side-by-Side
                  </button>
                )}
              </div>
              {dialect && (
                <Badge tone="neutral" className="font-mono uppercase">
                  {dialect}
                </Badge>
              )}
            </div>
            {hasDiff && (
              <Badge tone="accent">Tenant + LIMIT AST rewrite applied</Badge>
            )}
          </div>

          {viewMode === "split" && hasDiff ? (
            <div className="space-y-3">
              <SqlCodeBlock
                code={generatedSql || ""}
                label="Original Generated SQL"
                maxHeightClass="max-h-[240px]"
              />
              <SqlCodeBlock
                code={executedSql || ""}
                label="Executed SQL (Tenant & LIMIT Rewritten)"
                maxHeightClass="max-h-[240px]"
              />
            </div>
          ) : viewMode === "original" ? (
            <SqlCodeBlock
              code={generatedSql || executedSql || ""}
              label="Original Generated SQL"
            />
          ) : (
            <SqlCodeBlock
              code={executedSql || generatedSql || ""}
              label={
                executedSql
                  ? "Executed SQL (Tenant & LIMIT Rewritten)"
                  : "Generated SQL (Blocked Before Execution)"
              }
            />
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-[var(--border-strong)] bg-[var(--surface)] px-4 py-6 text-center text-sm text-[var(--ink-muted)]">
          No SQL statement was generated for this request.
        </div>
      )}

      {/* Referenced Tables & Columns */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[var(--ink)]">
            <Table2 className="h-3.5 w-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>Referenced Tables</span>
          </div>
          {validation.referenced_tables.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {validation.referenced_tables.map((t) => (
                <Badge key={t} tone="neutral" className="font-mono">
                  {t}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[var(--ink-muted)]">None resolved</p>
          )}
        </div>

        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[var(--ink)]">
            <Columns3 className="h-3.5 w-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>Referenced Columns</span>
          </div>
          {validation.referenced_columns.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {validation.referenced_columns.map((c) => (
                <Badge key={c} tone="neutral" className="font-mono">
                  {c}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[var(--ink-muted)]">None resolved</p>
          )}
        </div>
      </div>

      {/* Cost Meter + Explain Plan */}
      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Gauge className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
            <span className="text-sm font-semibold text-[var(--ink)]">
              Query Complexity & Cost Score
            </span>
          </div>
          <CostBadge level={cost.level} score={clampedCost} />
        </div>
        <div
          className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-[var(--surface-muted)]"
          role="meter"
          aria-valuenow={clampedCost}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Query cost score"
        >
          <div
            className={cn(
              "h-full rounded-full transition-all duration-300",
              cost.level === "low" && "bg-[var(--safe)]",
              cost.level === "medium" && "bg-[var(--warn)]",
              (cost.level === "high" || cost.level === "blocked") &&
                "bg-[var(--danger)]"
            )}
            style={{ width: `${Math.max(4, clampedCost)}%` }}
          />
        </div>
        {cost.reasons.length > 0 && (
          <ul className="mt-2.5 space-y-1 text-xs text-[var(--ink-muted)]">
            {cost.reasons.map((reason, idx) => (
              <li key={idx}>• {reason}</li>
            ))}
          </ul>
        )}
        {cost.explain_plan.length > 0 && (
          <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--surface-muted)] p-2.5">
            <div className="mb-1.5 font-mono text-[11px] font-semibold text-[var(--ink-muted)]">
              EXPLAIN QUERY PLAN
            </div>
            <div className="space-y-0.5 font-mono text-xs text-[var(--ink)]">
              {cost.explain_plan.map((line, idx) => (
                <div key={idx} className="whitespace-pre-wrap break-words">
                  {line}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Validation Checks Matrix */}
      <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2">
          <span className="text-xs font-semibold text-[var(--ink)]">
            AST & Policy Validation Matrix
          </span>
          <Badge tone={validation.passed ? "safe" : "danger"}>
            {validation.passed ? "All Checks Passed" : "Policy Blocked"}
          </Badge>
        </div>
        {validation.checks.length === 0 ? (
          <p className="p-4 text-xs text-[var(--ink-muted)]">
            No validation checks recorded.
          </p>
        ) : (
          <div className="divide-y divide-[var(--border)]">
            {validation.checks.map((check, idx) => {
              const meta = CHECK_ICON[check.status] || CHECK_ICON.skipped;
              const Icon = meta.icon;
              return (
                <div
                  key={`${check.name}-${idx}`}
                  className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-2.5 px-3.5 py-2.5 text-xs sm:grid-cols-[200px_auto_minmax(0,1fr)]"
                >
                  <div className="flex items-center gap-1.5 font-medium text-[var(--ink)]">
                    <Icon
                      className={cn("h-3.5 w-3.5 shrink-0", meta.color)}
                      aria-hidden="true"
                    />
                    <span className="truncate">{check.name}</span>
                  </div>
                  <Badge
                    tone={
                      check.status === "passed"
                        ? "safe"
                        : check.status === "warning"
                          ? "warn"
                          : check.status === "blocked"
                            ? "danger"
                            : "neutral"
                    }
                    className="hidden sm:inline-flex"
                  >
                    {meta.label}
                  </Badge>
                  <p className="text-[var(--ink-muted)]">{check.detail}</p>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
