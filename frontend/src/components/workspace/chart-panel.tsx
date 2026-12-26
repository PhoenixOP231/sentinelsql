"use client";

import React, { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AreaChart as AreaIcon,
  BarChart3,
  LineChart as LineIcon,
  PieChart as PieIcon,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { formatAxisValue, formatNumber, isNumericColumn } from "@/lib/format";
import type { ChartRecommendation, ChartType } from "@/lib/types";
import { Badge, EmptyState } from "@/components/ui/primitives";

const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
];

const SWITCHABLE_TYPES: {
  type: Exclude<ChartType, "table">;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { type: "bar", label: "Bar", icon: BarChart3 },
  { type: "line", label: "Line", icon: LineIcon },
  { type: "area", label: "Area", icon: AreaIcon },
  { type: "pie", label: "Pie", icon: PieIcon },
];

export interface ChartPanelProps {
  columns: string[];
  columnTypes: Record<string, string>;
  rows: Record<string, unknown>[];
  recommendation: ChartRecommendation;
}

function defaultChartType(rec: ChartRecommendation): Exclude<ChartType, "table"> {
  if (rec.recommended && rec.recommended !== "table") {
    return rec.recommended;
  }
  return "bar";
}

export function ChartPanel({
  columns,
  columnTypes,
  rows,
  recommendation,
}: ChartPanelProps) {
  const recKey = `${recommendation.recommended}|${recommendation.x_key || ""}|${(recommendation.y_keys || []).join(",")}`;
  const [override, setOverride] = useState<{
    recKey: string;
    type: Exclude<ChartType, "table">;
  } | null>(null);

  const chartType: Exclude<ChartType, "table"> =
    override && override.recKey === recKey
      ? override.type
      : defaultChartType(recommendation);

  const setChartType = (next: Exclude<ChartType, "table">) => {
    setOverride({ recKey, type: next });
  };

  const { xKey, yKeys, chartData, hasPctSplit } = useMemo(() => {
    const numericCols = columns.filter((col) =>
      isNumericColumn(col, columnTypes, rows)
    );
    const nonNumericCols = columns.filter((col) => !numericCols.includes(col));

    const inferredX =
      recommendation.x_key && columns.includes(recommendation.x_key)
        ? recommendation.x_key
        : nonNumericCols[0] || columns[0] || "";

    const validRecY = (recommendation.y_keys || []).filter(
      (k) => columns.includes(k) && numericCols.includes(k) && k !== inferredX
    );

    const inferredY =
      validRecY.length > 0
        ? validRecY
        : numericCols.filter((c) => c !== inferredX).slice(0, 3);

    const sliced = rows.slice(0, 60).map((row, idx) => {
      const point: Record<string, unknown> = {
        __label:
          row[inferredX] !== null && row[inferredX] !== undefined
            ? String(row[inferredX])
            : `Row ${idx + 1}`,
      };
      for (const key of inferredY) {
        const raw = row[key];
        point[key] = typeof raw === "number" ? raw : Number(raw) || 0;
      }
      return point;
    });

    const pctKeys = inferredY.filter((k) => /(pct|percent|rate|ratio|growth)/i.test(k));
    const nonPctKeys = inferredY.filter((k) => !pctKeys.includes(k));
    const hasPctSplit = pctKeys.length > 0 && nonPctKeys.length > 0;

    return {
      xKey: inferredX,
      yKeys: inferredY,
      chartData: sliced,
      hasPctSplit,
    };
  }, [columns, columnTypes, rows, recommendation]);

  const axisForKey = (key: string): "left" | "right" =>
    hasPctSplit && /(pct|percent|rate|ratio|growth)/i.test(key) ? "right" : "left";

  if (rows.length === 0 || yKeys.length === 0) {
    return (
      <EmptyState
        icon={BarChart3}
        title="Chart unavailable for this result shape"
        description="Visualization requires at least one numeric column and one returned row. Inspect the Results tab for the full tabular output."
      />
    );
  }

  const tooltipStyle: React.CSSProperties = {
    backgroundColor: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "8px",
    color: "var(--ink)",
    fontSize: "12px",
    boxShadow: "var(--shadow-popover)",
  };

  const primaryY = yKeys[0];

  const renderChart = () => {
    if (chartType === "bar") {
      return (
        <BarChart
          data={chartData}
          margin={{ top: 12, right: 16, left: 4, bottom: 20 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
          <XAxis
            dataKey="__label"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            yAxisId="left"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={false}
            tickLine={false}
            width={58}
          />
          {hasPctSplit && (
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
              tickFormatter={(v: number) => `${formatAxisValue(v)}%`}
              axisLine={false}
              tickLine={false}
              width={52}
            />
          )}
          <Tooltip
            contentStyle={tooltipStyle}
            labelStyle={{ color: "var(--ink)", fontWeight: 600, marginBottom: 4 }}
            formatter={(value: unknown, name: unknown) => [
              typeof value === "number" ? formatNumber(value, Number.isInteger(value) ? 0 : 2) : String(value ?? ""),
              String(name ?? ""),
            ]}
          />
          {yKeys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
          {yKeys.map((key, idx) => (
            <Bar
              key={key}
              yAxisId={axisForKey(key)}
              dataKey={key}
              name={key}
              fill={SERIES_COLORS[idx % SERIES_COLORS.length]}
              radius={[4, 4, 0, 0]}
              maxBarSize={48}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      );
    }

    if (chartType === "line") {
      return (
        <LineChart
          data={chartData}
          margin={{ top: 12, right: 16, left: 4, bottom: 20 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
          <XAxis
            dataKey="__label"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            yAxisId="left"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={false}
            tickLine={false}
            width={58}
          />
          {hasPctSplit && (
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
              tickFormatter={(v: number) => `${formatAxisValue(v)}%`}
              axisLine={false}
              tickLine={false}
              width={52}
            />
          )}
          <Tooltip
            contentStyle={tooltipStyle}
            labelStyle={{ color: "var(--ink)", fontWeight: 600, marginBottom: 4 }}
            formatter={(value: unknown, name: unknown) => [
              typeof value === "number" ? formatNumber(value, Number.isInteger(value) ? 0 : 2) : String(value ?? ""),
              String(name ?? ""),
            ]}
          />
          {yKeys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
          {yKeys.map((key, idx) => (
            <Line
              key={key}
              yAxisId={axisForKey(key)}
              type="monotone"
              dataKey={key}
              name={key}
              stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
              strokeWidth={2}
              dot={{ r: 3 }}
              activeDot={{ r: 5 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      );
    }

    if (chartType === "area") {
      return (
        <AreaChart
          data={chartData}
          margin={{ top: 12, right: 16, left: 4, bottom: 20 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
          <XAxis
            dataKey="__label"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            yAxisId="left"
            tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
            tickFormatter={formatAxisValue}
            axisLine={false}
            tickLine={false}
            width={58}
          />
          {hasPctSplit && (
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={{ fill: "var(--chart-tick)", fontSize: 11 }}
              tickFormatter={(v: number) => `${formatAxisValue(v)}%`}
              axisLine={false}
              tickLine={false}
              width={52}
            />
          )}
          <Tooltip
            contentStyle={tooltipStyle}
            labelStyle={{ color: "var(--ink)", fontWeight: 600, marginBottom: 4 }}
            formatter={(value: unknown, name: unknown) => [
              typeof value === "number" ? formatNumber(value, Number.isInteger(value) ? 0 : 2) : String(value ?? ""),
              String(name ?? ""),
            ]}
          />
          {yKeys.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
          {yKeys.map((key, idx) => (
            <Area
              key={key}
              yAxisId={axisForKey(key)}
              type="monotone"
              dataKey={key}
              name={key}
              stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
              fill={SERIES_COLORS[idx % SERIES_COLORS.length]}
              fillOpacity={0.16}
              strokeWidth={2}
              isAnimationActive={false}
            />
          ))}
        </AreaChart>
      );
    }

    const pieData = chartData.slice(0, 10);
    return (
      <PieChart>
        <Tooltip
          contentStyle={tooltipStyle}
          formatter={(value: unknown, name: unknown) => [
            typeof value === "number" ? formatNumber(value, Number.isInteger(value) ? 0 : 2) : String(value ?? ""),
            String(name ?? ""),
          ]}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Pie
          data={pieData}
          dataKey={primaryY}
          nameKey="__label"
          cx="50%"
          cy="48%"
          innerRadius={56}
          outerRadius={104}
          paddingAngle={2}
          isAnimationActive={false}
        >
          {pieData.map((_, idx) => (
            <Cell
              key={`slice-${idx}`}
              fill={SERIES_COLORS[idx % SERIES_COLORS.length]}
              stroke="var(--surface)"
              strokeWidth={1}
            />
          ))}
        </Pie>
      </PieChart>
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Chart type selector"
            className="inline-flex rounded-md border border-[var(--border)] bg-[var(--surface-muted)] p-0.5"
          >
            {SWITCHABLE_TYPES.map(({ type, label, icon: Icon }) => {
              const active = chartType === type;
              return (
                <button
                  key={type}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setChartType(type)}
                  className={cn(
                    "inline-flex h-8 items-center gap-1.5 rounded px-2.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]",
                    active
                      ? "bg-[var(--surface)] text-[var(--ink)] border border-[var(--border)]"
                      : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
          {recommendation.recommended !== "table" && (
            <Badge tone="accent">
              Recommended: {recommendation.recommended}
            </Badge>
          )}
        </div>
        <div className="font-mono text-xs text-[var(--ink-muted)]">
          X: <span className="text-[var(--ink)]">{xKey}</span> · Y:{" "}
          <span className="text-[var(--ink)]">{yKeys.join(", ")}</span>
        </div>
      </div>

      {recommendation.reason && (
        <p className="text-xs text-[var(--ink-muted)]">{recommendation.reason}</p>
      )}

      <div
        data-chart-type={chartType}
        className="h-[340px] w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4"
      >
        <ResponsiveContainer width="100%" height="100%">
          {renderChart()}
        </ResponsiveContainer>
      </div>

      {rows.length > 60 && (
        <p className="text-xs text-[var(--ink-muted)]">
          Showing first 60 rows in chart. Use the Results tab to search or export all{" "}
          {rows.length.toLocaleString("en-US")} rows.
        </p>
      )}
      {chartType === "pie" && rows.length > 10 && (
        <p className="text-xs text-[var(--ink-muted)]">
          Pie chart shows top 10 segments by <span className="font-mono">{primaryY}</span>.
        </p>
      )}
    </div>
  );
}
