"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Database,
  EyeOff,
  GitBranch,
  Key,
  Link2,
  Lock,
  RefreshCw,
  Search,
  Table2,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { ApiError, api } from "@/lib/api";
import type { SchemaRelationship, SchemaResponse } from "@/lib/types";
import { AuthGate } from "@/components/auth-gate";
import {
  Badge,
  Button,
  EmptyState,
  Input,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

function SchemaRelationDiagram({
  tables,
  relationships,
  selectedTable,
  onSelectTable,
}: {
  tables: string[];
  relationships: SchemaRelationship[];
  selectedTable: string | null;
  onSelectTable: (name: string) => void;
}) {
  const cols = 3;
  const nodeW = 164;
  const nodeH = 44;
  const gapX = 56;
  const gapY = 44;
  const padX = 24;
  const padY = 24;

  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    tables.forEach((name, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      map.set(name, {
        x: padX + col * (nodeW + gapX),
        y: padY + row * (nodeH + gapY),
      });
    });
    return map;
  }, [tables]);

  const rows = Math.max(1, Math.ceil(tables.length / cols));
  const width = padX * 2 + cols * nodeW + (cols - 1) * gapX;
  const height = padY * 2 + rows * nodeH + (rows - 1) * gapY;

  return (
    <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] p-2">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[540px]"
        role="img"
        aria-label="Foreign key relationship diagram"
      >
        {relationships.map((rel, idx) => {
          const from = positions.get(rel.from_table);
          const to = positions.get(rel.to_table);
          if (!from || !to) return null;
          const x1 = from.x + nodeW / 2;
          const y1 = from.y + nodeH / 2;
          const x2 = to.x + nodeW / 2;
          const y2 = to.y + nodeH / 2;
          const highlighted =
            selectedTable === rel.from_table || selectedTable === rel.to_table;
          return (
            <line
              key={`${rel.from_table}.${rel.from_column}-${rel.to_table}.${rel.to_column}-${idx}`}
              x1={x1}
              y1={y1}
              x2={x2}
              y2={y2}
              stroke={highlighted ? "var(--accent)" : "var(--border-strong)"}
              strokeWidth={highlighted ? 2 : 1.25}
              strokeOpacity={highlighted ? 0.95 : 0.65}
            />
          );
        })}

        {tables.map((name) => {
          const pos = positions.get(name);
          if (!pos) return null;
          const active = selectedTable === name;
          const isRelated =
            selectedTable !== null &&
            relationships.some(
              (r) =>
                (r.from_table === selectedTable && r.to_table === name) ||
                (r.to_table === selectedTable && r.from_table === name)
            );
          return (
            <g
              key={name}
              transform={`translate(${pos.x}, ${pos.y})`}
              onClick={() => onSelectTable(name)}
              style={{ cursor: "pointer" }}
            >
              <rect
                width={nodeW}
                height={nodeH}
                rx={6}
                fill={active ? "var(--accent-soft)" : "var(--surface)"}
                stroke={
                  active
                    ? "var(--accent)"
                    : isRelated
                      ? "var(--safe)"
                      : "var(--border-strong)"
                }
                strokeWidth={active ? 1.75 : 1}
              />
              <text
                x={nodeW / 2}
                y={nodeH / 2 + 4}
                textAnchor="middle"
                fill={active ? "var(--accent)" : "var(--ink)"}
                fontSize={12}
                fontFamily="var(--font-mono)"
                fontWeight={active ? 600 : 500}
              >
                {name}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function SchemaPage() {
  const [schema, setSchema] = useState<SchemaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [selectedTableName, setSelectedTableName] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"columns" | "relations">("columns");

  const loadSchema = useCallback(async (refresh = false) => {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const data = await api.getSchema(undefined, refresh);
      setSchema(data);
      setSelectedTableName((curr) => {
        if (curr && data.tables.some((t) => t.name === curr)) return curr;
        return data.tables[0]?.name || null;
      });
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to load database schema."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getSchema(undefined, false)
      .then((data) => {
        if (!active) return;
        setSchema(data);
        setSelectedTableName((curr) => {
          if (curr && data.tables.some((t) => t.name === curr)) return curr;
          return data.tables[0]?.name || null;
        });
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiError ? err.detail : "Failed to load database schema."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const filteredTables = useMemo(() => {
    if (!schema) return [];
    const needle = search.trim().toLowerCase();
    if (!needle) return schema.tables;
    return schema.tables.filter(
      (t) =>
        t.name.toLowerCase().includes(needle) ||
        t.columns.some((c) => c.name.toLowerCase().includes(needle))
    );
  }, [schema, search]);

  const activeTable = useMemo(
    () =>
      schema?.tables.find((t) => t.name === selectedTableName) ||
      filteredTables[0] ||
      null,
    [schema, selectedTableName, filteredTables]
  );

  const visibleRelations = useMemo(() => {
    if (!schema) return [];
    if (!activeTable) return schema.relationships;
    return schema.relationships.filter(
      (r) =>
        r.from_table === activeTable.name || r.to_table === activeTable.name
    );
  }, [schema, activeTable]);

  const restrictedCount =
    schema?.restricted_table_count ??
    (schema?.total_tables_in_db
      ? Math.max(0, schema.total_tables_in_db - schema.tables.length)
      : 0);

  return (
    <AuthGate>
      <PageHeader
        title="Schema Explorer"
        description="Inspect authorized tables, column types, masked PII markers, and foreign-key relationships scoped to your active role."
        actions={
          <>
            {schema && (
              <Badge tone={schema.cache_hit ? "safe" : "neutral"}>
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{schema.cache_hit ? "Cache hit" : "Fresh fetch"}</span>
              </Badge>
            )}
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              onClick={() => void loadSchema(true)}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Refresh schema</span>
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

      {schema && restrictedCount > 0 && (
        <div className="mb-4 flex items-center gap-2.5 rounded-lg border border-[var(--warn)]/30 bg-[var(--warn-soft)]/60 px-3.5 py-2.5 text-xs text-[var(--ink)]">
          <Lock className="h-4 w-4 shrink-0 text-[var(--warn)]" aria-hidden="true" />
          <span>
            <strong>{restrictedCount}</strong> table
            {restrictedCount === 1 ? " is" : "s are"} hidden under the{" "}
            <span className="font-mono font-medium">{schema.role}</span> role
            policy. Only authorized metadata is returned to both the UI and LLM context.
          </span>
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
          <Skeleton className="h-[460px]" />
          <Skeleton className="h-[460px]" />
        </div>
      ) : !schema || schema.tables.length === 0 ? (
        <EmptyState
          icon={Database}
          title="No tables available"
          description="Your current role has no authorized tables on this connection."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[270px_minmax(0,1fr)]">
          {/* Table List Sidebar */}
          <div className="flex flex-col rounded-lg border border-[var(--border)] bg-[var(--surface)]">
            <div className="border-b border-[var(--border)] p-3">
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
                  aria-hidden="true"
                />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search tables or columns…"
                  aria-label="Search tables or columns"
                  className="pl-8"
                />
              </div>
              <div className="mt-2 flex items-center justify-between text-[11px] text-[var(--ink-muted)]">
                <span className="font-mono uppercase">{schema.dialect}</span>
                <span className="font-mono tabular-nums">
                  {filteredTables.length} / {schema.tables.length} tables
                </span>
              </div>
            </div>
            <div className="max-h-[520px] space-y-0.5 overflow-y-auto p-2">
              {filteredTables.map((table) => {
                const active = activeTable?.name === table.name;
                const maskedCount = table.columns.filter(
                  (c) => c.is_masked || c.is_denied
                ).length;
                return (
                  <button
                    key={table.name}
                    type="button"
                    onClick={() => setSelectedTableName(table.name)}
                    className={cn(
                      "flex min-h-[44px] w-full items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-left transition-colors duration-150 sm:min-h-[38px]",
                      active
                        ? "border-[var(--accent)]/30 bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "border-transparent text-[var(--ink)] hover:bg-[var(--surface-muted)]"
                    )}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <Table2 className="h-3.5 w-3.5 shrink-0 opacity-75" aria-hidden="true" />
                      <span className="truncate font-mono text-xs font-medium">
                        {table.name}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-1 font-mono text-[10px] tabular-nums text-[var(--ink-muted)]">
                      {maskedCount > 0 && (
                        <EyeOff
                          className="h-3 w-3 text-[var(--warn)]"
                          aria-label={`${maskedCount} masked columns`}
                        />
                      )}
                      <span>{table.columns.length}</span>
                    </span>
                  </button>
                );
              })}
              {filteredTables.length === 0 && (
                <p className="px-2 py-6 text-center text-xs text-[var(--ink-muted)]">
                  No matches for &ldquo;{search}&rdquo;.
                </p>
              )}
            </div>
          </div>

          {/* Detail Panel */}
          <div className="min-w-0 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
              <div>
                <h2 className="font-mono text-base font-semibold text-[var(--ink)]">
                  {activeTable?.name || "Select a table"}
                </h2>
                {activeTable?.description && (
                  <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                    {activeTable.description}
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {typeof activeTable?.row_count === "number" && (
                  <Badge tone="neutral" className="font-mono tabular-nums">
                    ~{activeTable.row_count.toLocaleString("en-US")} rows
                  </Badge>
                )}
                <div
                  role="group"
                  aria-label="Schema detail view"
                  className="inline-flex rounded-md border border-[var(--border)] bg-[var(--surface-muted)] p-0.5"
                >
                  <button
                    type="button"
                    aria-pressed={viewMode === "columns"}
                    onClick={() => setViewMode("columns")}
                    className={cn(
                      "rounded px-2.5 py-1 text-xs font-medium",
                      viewMode === "columns"
                        ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                        : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    )}
                  >
                    Columns
                  </button>
                  <button
                    type="button"
                    aria-pressed={viewMode === "relations"}
                    onClick={() => setViewMode("relations")}
                    className={cn(
                      "inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium",
                      viewMode === "relations"
                        ? "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink)]"
                        : "border border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    )}
                  >
                    <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Relationships ({schema.relationships.length})</span>
                  </button>
                </div>
              </div>
            </div>

            {viewMode === "columns" && activeTable ? (
              <div className="space-y-3">
                {activeTable.denied_columns &&
                  activeTable.denied_columns.length > 0 && (
                    <div className="flex items-center gap-2 rounded-lg border border-[var(--warn)]/30 bg-[var(--warn-soft)]/50 px-3.5 py-2 text-xs text-[var(--ink)]">
                      <EyeOff
                        className="h-3.5 w-3.5 shrink-0 text-[var(--warn)]"
                        aria-hidden="true"
                      />
                      <span>
                        Columns hidden by <span className="font-mono">{schema.role}</span> RBAC policy:{" "}
                        <span className="font-mono font-medium">
                          {activeTable.denied_columns.join(", ")}
                        </span>
                      </span>
                    </div>
                  )}
                <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead className="bg-[var(--surface-muted)] text-xs font-semibold text-[var(--ink-muted)]">
                      <tr>
                        <th scope="col" className="border-b border-[var(--border)] px-3.5 py-2.5">
                          Column
                        </th>
                        <th scope="col" className="border-b border-[var(--border)] px-3.5 py-2.5">
                          Type
                        </th>
                        <th scope="col" className="border-b border-[var(--border)] px-3.5 py-2.5">
                          Nullable
                        </th>
                        <th scope="col" className="border-b border-[var(--border)] px-3.5 py-2.5">
                          Constraints
                        </th>
                        <th scope="col" className="border-b border-[var(--border)] px-3.5 py-2.5">
                          Description
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {activeTable.columns.map((col) => {
                        const masked = Boolean(col.is_masked || col.is_denied);
                        return (
                          <tr
                            key={col.name}
                            className="hover:bg-[var(--surface-muted)]/60"
                          >
                            <td className="px-3.5 py-2.5 font-mono text-xs font-medium text-[var(--ink)]">
                              {col.name}
                            </td>
                            <td className="px-3.5 py-2.5 font-mono text-xs text-[var(--ink-muted)]">
                              {col.type}
                            </td>
                            <td className="px-3.5 py-2.5 text-xs text-[var(--ink-muted)]">
                              {col.nullable ? "Yes" : "No"}
                            </td>
                            <td className="px-3.5 py-2.5">
                              <div className="flex flex-wrap gap-1">
                                {col.primary_key && (
                                  <Badge tone="accent" className="text-[10px]">
                                    <Key className="h-3 w-3" aria-hidden="true" />
                                    PK
                                  </Badge>
                                )}
                                {col.foreign_key && (
                                  <Badge tone="neutral" className="font-mono text-[10px]">
                                    <Link2 className="h-3 w-3" aria-hidden="true" />
                                    {col.foreign_key}
                                  </Badge>
                                )}
                                {masked && (
                                  <Badge tone="warn" className="text-[10px]">
                                    <EyeOff className="h-3 w-3" aria-hidden="true" />
                                    Masked
                                  </Badge>
                                )}
                                {!col.primary_key && !col.foreign_key && !masked && (
                                  <span className="text-xs text-[var(--ink-muted)]">
                                    —
                                  </span>
                                )}
                              </div>
                            </td>
                            <td className="px-3.5 py-2.5 text-xs text-[var(--ink-muted)]">
                              {col.description || "—"}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <SchemaRelationDiagram
                  tables={schema.tables.map((t) => t.name)}
                  relationships={schema.relationships}
                  selectedTable={activeTable?.name || null}
                  onSelectTable={(name) => setSelectedTableName(name)}
                />
                <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                  <div className="border-b border-[var(--border)] bg-[var(--surface-muted)] px-3.5 py-2 text-xs font-semibold text-[var(--ink)]">
                    Foreign Keys {activeTable ? `touching ${activeTable.name}` : ""}
                  </div>
                  {visibleRelations.length === 0 ? (
                    <p className="p-4 text-xs text-[var(--ink-muted)]">
                      No foreign-key relationships found for this table.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse text-left text-xs">
                        <thead className="bg-[var(--surface)] text-[var(--ink-muted)]">
                          <tr>
                            <th className="border-b border-[var(--border)] px-3.5 py-2">
                              Source Column
                            </th>
                            <th className="border-b border-[var(--border)] px-3.5 py-2">
                              References
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--border)] font-mono">
                          {visibleRelations.map((rel, idx) => (
                            <tr key={idx}>
                              <td className="px-3.5 py-2 text-[var(--ink)]">
                                {rel.from_table}.{rel.from_column}
                              </td>
                              <td className="px-3.5 py-2 text-[var(--accent)]">
                                {rel.to_table}.{rel.to_column}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </AuthGate>
  );
}
