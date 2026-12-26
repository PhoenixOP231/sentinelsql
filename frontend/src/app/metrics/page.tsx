"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, RefreshCw } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import {
  formatCostUsd,
  formatLatency,
  formatNumber,
  formatPercent,
  formatShortDate,
} from "@/lib/format";
import type { MetricsSummaryResponse } from "@/lib/types";
import { useAuth } from "@/components/auth-provider";
import { AuthGate } from "@/components/auth-gate";
import {
  Badge,
  Button,
  EmptyState,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

const STATUS_COLORS: Record<string, string> = {
  verified: "var(--safe)",
  blocked: "var(--danger)",
  ambiguous: "var(--chart-1)",
  needs_confirmation: "var(--warn)",
  error: "var(--chart-5)",
};

export default function MetricsPage() {
  const { isLiveLlm } = useAuth();
  const [data, setData] = useState<MetricsSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMetrics();
      setData(res);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to load metrics summary."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getMetrics()
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiError ? err.detail : "Failed to load metrics summary."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const tooltipStyle: React.CSSProperties = {
    backgroundColor: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "8px",
    color: "var(--ink)",
    fontSize: "12px",
    boxShadow: "var(--shadow-popover)",
  };

  return (
    <AuthGate>
      <PageHeader
        title="Metrics & Cost"
        description="Operational telemetry across query outcomes, guardrail blocks, cache hits, latency, and estimated LLM token spend."
        actions={
          <>
            <Badge tone={isLiveLlm ? "safe" : "warn"}>
              {isLiveLlm ? "Live telemetry" : "Demo / Synthetic telemetry"}
            </Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void loadMetrics()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Refresh</span>
            </Button>
          </>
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

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-24" />
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-[320px]" />
            <Skeleton className="h-[320px]" />
          </div>
        </div>
      ) : !data ? (
        <EmptyState
          icon={Activity}
          title="No telemetry yet"
          description="Execute queries in the workspace to populate usage, latency, and guardrail metrics."
        />
      ) : (
        <div className="space-y-5">
          {/* Unified KPI Strip (flat hairline dividers, tabular numerals) */}
          <div className="grid grid-cols-2 divide-y divide-[var(--border)] overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)] sm:grid-cols-3 sm:divide-x lg:grid-cols-6 lg:divide-y-0">
            {[
              { label: "Total Queries", value: formatNumber(data.total_queries) },
              {
                label: "Blocked Attempts",
                value: formatNumber(data.blocked_queries),
                tone: data.blocked_queries > 0 ? "text-[var(--danger)]" : "",
              },
              { label: "Success Rate", value: formatPercent(data.success_rate) },
              { label: "Avg Latency", value: formatLatency(data.avg_latency_ms) },
              { label: "Cache Hit Rate", value: formatPercent(data.cache_hit_rate) },
              {
                label: "Tokens / Est. Cost",
                value: `${formatNumber(data.total_tokens)}`,
                sub: formatCostUsd(data.total_estimated_cost_usd),
              },
            ].map((item) => (
              <div key={item.label} className="p-4">
                <div className="text-xs font-medium text-[var(--ink-muted)]">
                  {item.label}
                </div>
                <div
                  className={`mt-1.5 font-mono text-xl font-semibold tabular-nums text-[var(--ink)] ${item.tone || ""}`}
                >
                  {item.value}
                </div>
                {item.sub && (
                  <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                    {item.sub}
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Primary Charts */}
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Queries by Day Stacked Bar */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
              <h2 className="text-sm font-semibold text-[var(--ink)]">
                Queries by Day
              </h2>
              <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                Daily volume grouped by pipeline outcome.
              </p>
              <div className="mt-3 h-[280px] w-full">
                {data.queries_by_day.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-[var(--ink-muted)]">
                    No daily records yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.queries_by_day}
                      margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
                      <XAxis
                        dataKey="date"
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        tickFormatter={formatShortDate}
                        axisLine={{ stroke: "var(--border)" }}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        allowDecimals={false}
                        width={36}
                      />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="verified" name="Verified" stackId="a" fill="var(--safe)" maxBarSize={72} isAnimationActive={false} />
                      <Bar dataKey="blocked" name="Blocked" stackId="a" fill="var(--danger)" maxBarSize={72} isAnimationActive={false} />
                      <Bar dataKey="ambiguous" name="Ambiguous" stackId="a" fill="var(--chart-1)" maxBarSize={72} isAnimationActive={false} />
                      <Bar dataKey="error" name="Error" stackId="a" fill="var(--warn)" radius={[3, 3, 0, 0]} maxBarSize={72} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            {/* Status Breakdown */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
              <h2 className="text-sm font-semibold text-[var(--ink)]">
                Status Breakdown
              </h2>
              <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                Distribution of verified, blocked, ambiguous, and error outcomes.
              </p>
              <div className="mt-3 h-[280px] w-full">
                {data.status_breakdown.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-[var(--ink-muted)]">
                    No status data yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.status_breakdown}
                      margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
                      <XAxis
                        dataKey="name"
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        axisLine={{ stroke: "var(--border)" }}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        allowDecimals={false}
                        width={36}
                      />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Bar dataKey="count" name="Queries" radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false}>
                        {data.status_breakdown.map((entry) => (
                          <Cell
                            key={entry.name}
                            fill={
                              STATUS_COLORS[entry.name.toLowerCase()] ||
                              "var(--chart-1)"
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>

          {/* Secondary Row: Provider Breakdown + Top Blocked Reasons */}
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Provider Breakdown Table */}
            <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
              <div className="border-b border-[var(--border)] px-4 py-3">
                <h2 className="text-sm font-semibold text-[var(--ink)]">
                  Provider Breakdown
                </h2>
                <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                  Token estimates and query volume by SQL generation adapter.
                </p>
              </div>
              {data.provider_breakdown.length === 0 ? (
                <p className="p-4 text-xs text-[var(--ink-muted)]">
                  No provider activity recorded yet.
                </p>
              ) : (
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-[var(--surface-muted)] text-[var(--ink-muted)]">
                    <tr>
                      <th className="border-b border-[var(--border)] px-4 py-2">
                        Provider
                      </th>
                      <th className="border-b border-[var(--border)] px-4 py-2 text-right">
                        Queries
                      </th>
                      <th className="border-b border-[var(--border)] px-4 py-2 text-right">
                        Tokens
                      </th>
                      <th className="border-b border-[var(--border)] px-4 py-2 text-right">
                        Est. Cost
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {data.provider_breakdown.map((p) => (
                      <tr key={p.name}>
                        <td className="px-4 py-2.5 font-mono font-medium text-[var(--ink)]">
                          {p.name}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums">
                          {formatNumber(p.count)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums text-[var(--ink-muted)]">
                          {formatNumber(p.tokens ?? 0)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums text-[var(--ink-muted)]">
                          {formatCostUsd(p.estimated_cost_usd ?? 0)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            {/* Top Blocked Reasons Horizontal Bar */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
              <h2 className="text-sm font-semibold text-[var(--ink)]">
                Top Blocked Reasons
              </h2>
              <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                Guardrail policies triggered most often by user or adversarial prompts.
              </p>
              <div className="mt-3 h-[240px] w-full">
                {data.top_blocked_reasons.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-[var(--ink-muted)]">
                    No blocked queries recorded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.top_blocked_reasons.slice(0, 6)}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 8, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" horizontal={false} />
                      <XAxis
                        type="number"
                        allowDecimals={false}
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        axisLine={{ stroke: "var(--border)" }}
                        tickLine={false}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={210}
                        tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
                        tickFormatter={(v: string) =>
                          v.length > 32 ? `${v.slice(0, 30)}…` : v
                        }
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Bar
                        dataKey="count"
                        name="Blocked"
                        fill="var(--danger)"
                        radius={[0, 4, 4, 0]}
                        maxBarSize={26}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>

          <p className="text-xs text-[var(--ink-muted)]">
            {data.is_demo_telemetry !== false && !isLiveLlm
              ? "Telemetry note: In Demo Mode (Deterministic Engine), token counts and USD cost estimates are calculated deterministically to demonstrate cost-accounting pipelines — no external LLM billing occurred."
              : "Telemetry reflects recorded requests scoped to your active tenant."}
          </p>
        </div>
      )}
    </AuthGate>
  );
}
