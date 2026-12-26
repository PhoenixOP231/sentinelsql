"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  MinusCircle,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { formatLatency } from "@/lib/format";
import type { InjectionReport, QueryMetrics, TraceStatus, TraceStep } from "@/lib/types";
import { Badge } from "@/components/ui/primitives";

export interface GuardrailsPanelProps {
  trace: TraceStep[];
  injection?: InjectionReport | null;
  metrics: QueryMetrics;
}

const TRACE_META: Record<
  TraceStatus,
  { icon: React.ComponentType<{ className?: string }>; color: string; tone: "safe" | "warn" | "danger" | "neutral" }
> = {
  passed: { icon: CheckCircle2, color: "text-[var(--safe)]", tone: "safe" },
  warning: { icon: AlertTriangle, color: "text-[var(--warn)]", tone: "warn" },
  blocked: { icon: ShieldAlert, color: "text-[var(--danger)]", tone: "danger" },
  error: { icon: XCircle, color: "text-[var(--danger)]", tone: "danger" },
  skipped: { icon: MinusCircle, color: "text-[var(--ink-muted)]", tone: "neutral" },
};

export function GuardrailsPanel({
  trace,
  injection,
  metrics,
}: GuardrailsPanelProps) {
  const flagged = Boolean(injection?.flagged);
  const score = injection?.score ?? 0;

  return (
    <div className="space-y-4">
      {/* Scanner + Retry Summary Row */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div
          className={cn(
            "rounded-lg border p-3.5",
            flagged
              ? "border-[var(--danger)]/30 bg-[var(--danger-soft)]/50"
              : "border-[var(--border)] bg-[var(--surface)]"
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
              {flagged ? (
                <ShieldAlert className="h-4 w-4 text-[var(--danger)]" aria-hidden="true" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-[var(--safe)]" aria-hidden="true" />
              )}
              <span>Prompt-Injection Scanner</span>
            </div>
            <Badge tone={flagged ? "danger" : "safe"} className="font-mono tabular-nums">
              {flagged
                ? `Flagged · ${injection?.signals?.length || 1} signal${(injection?.signals?.length || 1) === 1 ? "" : "s"}`
                : `Clean (${score})`}
            </Badge>
          </div>
          {injection?.signals && injection.signals.length > 0 ? (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {injection.signals.map((sig, idx) => (
                <Badge key={idx} tone="danger" className="font-mono text-[11px]">
                  {sig}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-xs text-[var(--ink-muted)]">
              No override, smuggling, or secret-exfiltration signals detected.
            </p>
          )}
        </div>

        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--ink)]">
              <RefreshCw className="h-4 w-4 text-[var(--ink-muted)]" aria-hidden="true" />
              <span>Bounded Self-Correction</span>
            </div>
            <Badge tone="neutral" className="font-mono tabular-nums">
              {metrics.correction_attempts} / 2 attempts
            </Badge>
          </div>
          <p className="mt-2 text-xs text-[var(--ink-muted)]">
            Every retry re-enters the full SQLGlot AST validator, RBAC filter, and tenant rewrite pipeline.
          </p>
        </div>
      </div>

      {/* 15-Step Pipeline Trace */}
      <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2">
          <span className="text-xs font-semibold text-[var(--ink)]">
            15-Step Guarded Execution Trace
          </span>
          <span className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">
            Total: {formatLatency(metrics.total_ms)}
          </span>
        </div>

        {trace.length === 0 ? (
          <p className="p-4 text-xs text-[var(--ink-muted)]">
            No pipeline trace recorded for this execution.
          </p>
        ) : (
          <ol className="divide-y divide-[var(--border)]">
            {trace.map((step) => {
              const meta = TRACE_META[step.status] || TRACE_META.skipped;
              const Icon = meta.icon;
              return (
                <li
                  key={`${step.step}-${step.name}`}
                  className="grid grid-cols-[28px_auto_minmax(0,1fr)_auto] items-start gap-2.5 px-3.5 py-2.5 text-xs"
                >
                  <span className="font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                    {String(step.step).padStart(2, "0")}
                  </span>
                  <Icon
                    className={cn("mt-0.5 h-3.5 w-3.5 shrink-0", meta.color)}
                    aria-hidden="true"
                  />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-[var(--ink)]">
                        {step.name}
                      </span>
                      <Badge tone={meta.tone} className="px-1.5 py-0 text-[10px]">
                        {step.status}
                      </Badge>
                    </div>
                    <p className="mt-0.5 text-[var(--ink-muted)]">{step.detail}</p>
                  </div>
                  <span className="whitespace-nowrap font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                    {formatLatency(step.duration_ms)}
                  </span>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </div>
  );
}
