"use client";

import { useMemo, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Download,
  FileJson,
  Lock,
  Search,
  Table2,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { formatCellValue, isNumericColumn } from "@/lib/format";
import { Badge, Button, EmptyState, Input, Select } from "@/components/ui/primitives";

export interface ResultsTableProps {
  columns: string[];
  columnTypes: Record<string, string>;
  rows: Record<string, unknown>[];
  rowCount: number;
  truncated: boolean;
  canExport: boolean;
  onExport?: (format: "csv" | "json") => Promise<void> | void;
  exportingFormat?: "csv" | "json" | null;
}

export function ResultsTable({
  columns,
  columnTypes,
  rows,
  rowCount,
  truncated,
  canExport,
  onExport,
  exportingFormat = null,
}: ResultsTableProps) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState("");

  const numericCols = useMemo(() => {
    const set = new Set<string>();
    for (const col of columns) {
      if (isNumericColumn(col, columnTypes, rows)) set.add(col);
    }
    return set;
  }, [columns, columnTypes, rows]);

  const columnDefs = useMemo<ColumnDef<Record<string, unknown>>[]>(
    () =>
      columns.map((col) => ({
        id: col,
        accessorFn: (row) => row[col],
        header: col,
        cell: (info) => {
          const val = info.getValue();
          if (val === null || val === undefined) {
            return (
              <span className="inline-flex rounded bg-[var(--surface-muted)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--ink-muted)]">
                NULL
              </span>
            );
          }
          return (
            <span
              className={cn(
                numericCols.has(col) && "font-mono tabular-nums"
              )}
            >
              {formatCellValue(val)}
            </span>
          );
        },
        sortUndefined: "last",
        sortDescFirst: false,
        enableGlobalFilter: true,
      })),
    [columns, numericCols]
  );

  const table = useReactTable({
    data: rows,
    columns: columnDefs,
    state: {
      sorting,
      globalFilter,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getColumnCanGlobalFilter: () => true,
    globalFilterFn: (row, columnId, filterValue) => {
      const needle = String(filterValue || "").toLowerCase().trim();
      if (!needle) return true;
      const value = row.getValue(columnId);
      if (value === null || value === undefined) return needle === "null";
      return String(value).toLowerCase().includes(needle);
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: {
      pagination: {
        pageSize: 25,
      },
    },
  });

  if (columns.length === 0) {
    return (
      <EmptyState
        icon={Table2}
        title="No tabular results returned"
        description="Run a verified read-only query to inspect rows here."
      />
    );
  }

  const filteredCount = table.getFilteredRowModel().rows.length;
  const { pageIndex, pageSize } = table.getState().pagination;
  const pageCount = Math.max(1, table.getPageCount());
  const startRow = filteredCount === 0 ? 0 : pageIndex * pageSize + 1;
  const endRow = Math.min(filteredCount, (pageIndex + 1) * pageSize);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[180px] max-w-[280px] flex-1">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
              aria-hidden="true"
            />
            <Input
              value={globalFilter}
              onChange={(e) => {
                setGlobalFilter(e.target.value);
                table.setPageIndex(0);
              }}
              placeholder="Filter rows…"
              aria-label="Filter result rows"
              className="pl-8"
            />
          </div>
          <Badge tone="neutral" className="font-mono tabular-nums">
            {filteredCount === rowCount
              ? `${rowCount.toLocaleString("en-US")} row${rowCount === 1 ? "" : "s"}`
              : `${filteredCount.toLocaleString("en-US")} of ${rowCount.toLocaleString("en-US")}`}
          </Badge>
          {truncated && (
            <Badge tone="warn">
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Truncated at limit</span>
            </Badge>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {canExport ? (
            <>
              <Button
                variant="secondary"
                size="sm"
                loading={exportingFormat === "csv"}
                disabled={!onExport || exportingFormat !== null || rows.length === 0}
                onClick={() => onExport?.("csv")}
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Export CSV</span>
              </Button>
              <Button
                variant="secondary"
                size="sm"
                loading={exportingFormat === "json"}
                disabled={!onExport || exportingFormat !== null || rows.length === 0}
                onClick={() => onExport?.("json")}
              >
                <FileJson className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Export JSON</span>
              </Button>
            </>
          ) : (
            <Badge
              tone="neutral"
              title="Your current role does not have export permission."
            >
              <Lock className="h-3 w-3" aria-hidden="true" />
              <span>Export restricted</span>
            </Badge>
          )}
        </div>
      </div>

      {/* Scrollable Data Grid */}
      <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
        <div className="max-h-[460px] overflow-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="sticky top-0 z-10 bg-[var(--surface-muted)]">
              {table.getHeaderGroups().map((headerGroup) => (
                <tr key={headerGroup.id}>
                  {headerGroup.headers.map((header) => {
                    const sorted = header.column.getIsSorted();
                    const isNum = numericCols.has(header.id);
                    const declaredType = columnTypes[header.id];
                    return (
                      <th
                        key={header.id}
                        scope="col"
                        aria-sort={
                          sorted === "asc"
                            ? "ascending"
                            : sorted === "desc"
                              ? "descending"
                              : "none"
                        }
                        className={cn(
                          "border-b border-[var(--border)] px-3 py-2 text-xs font-semibold text-[var(--ink-muted)]",
                          isNum && "text-right"
                        )}
                      >
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className={cn(
                            "inline-flex items-center gap-1 rounded px-0.5 py-0.5 text-left transition-colors duration-150 hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]",
                            isNum && "flex-row-reverse"
                          )}
                        >
                          <span className="whitespace-nowrap">{header.id}</span>
                          {sorted === "asc" ? (
                            <ArrowUp className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
                          ) : sorted === "desc" ? (
                            <ArrowDown className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />
                          ) : (
                            <ArrowUpDown className="h-3 w-3 opacity-50" aria-hidden="true" />
                          )}
                        </button>
                        {declaredType && (
                          <div
                            className={cn(
                              "font-mono text-[10px] font-normal text-[var(--ink-muted)]/80",
                              isNum && "text-right"
                            )}
                          >
                            {declaredType}
                          </div>
                        )}
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {table.getRowModel().rows.length === 0 ? (
                <tr>
                  <td
                    colSpan={columns.length}
                    className="px-4 py-8 text-center text-sm text-[var(--ink-muted)]"
                  >
                    {globalFilter
                      ? `No rows match "${globalFilter}".`
                      : "Query returned 0 rows."}
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="transition-colors duration-100 hover:bg-[var(--surface-muted)]/70"
                  >
                    {row.getVisibleCells().map((cell) => {
                      const isNum = numericCols.has(cell.column.id);
                      return (
                        <td
                          key={cell.id}
                          className={cn(
                            "max-w-[280px] truncate px-3 py-2 text-[13px] text-[var(--ink)]",
                            isNum && "text-right"
                          )}
                          title={formatCellValue(cell.getValue())}
                        >
                          {flexRender(
                            cell.column.columnDef.cell,
                            cell.getContext()
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--ink-muted)]">
          <div className="flex items-center gap-2 font-mono tabular-nums">
            <span>
              {startRow}–{endRow} of {filteredCount}
            </span>
            <Select
              aria-label="Rows per page"
              value={String(pageSize)}
              onChange={(e) => table.setPageSize(Number(e.target.value))}
              className="h-7 px-2 pr-6 text-xs sm:h-7"
            >
              {[10, 25, 50, 100].map((size) => (
                <option key={size} value={size}>
                  {size} / page
                </option>
              ))}
            </Select>
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="secondary"
              size="sm"
              aria-label="Previous page"
              disabled={!table.getCanPreviousPage()}
              onClick={() => table.previousPage()}
              className="h-8 px-2"
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Prev</span>
            </Button>
            <span className="px-2 font-mono tabular-nums">
              {pageIndex + 1} / {pageCount}
            </span>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Next page"
              disabled={!table.getCanNextPage()}
              onClick={() => table.nextPage()}
              className="h-8 px-2"
            >
              <span>Next</span>
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
