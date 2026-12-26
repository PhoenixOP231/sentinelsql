import type {
  AuditEvent,
  AuditListResponse,
  ChartRecommendation,
  ChartType,
  CheckStatus,
  ConnectionSummary,
  CostEstimate,
  DbDialect,
  HistoryItem,
  HistoryListResponse,
  InjectionReport,
  MetricsBreakdownItem,
  MetricsDailyPoint,
  MetricsSummaryResponse,
  Permissions,
  QueryResponse,
  QueryStatus,
  SavedQueriesResponse,
  SavedQuery,
  TraceStatus,
  TraceStep,
  UserProfile,
  UserRole,
  ValidationCheck,
  ValidationReport,
} from "./types";

function asRecord(v: unknown): Record<string, unknown> {
  return v && typeof v === "object" && !Array.isArray(v)
    ? (v as Record<string, unknown>)
    : {};
}

function asString(v: unknown, fallback = ""): string {
  return typeof v === "string" ? v : fallback;
}

function asNumber(v: unknown, fallback = 0): number {
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

function asStringArray(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
}

function normalizeStatus(raw: unknown): QueryStatus {
  const s = asString(raw, "error").toLowerCase();
  if (s === "verified" || s === "succeeded" || s === "ok" || s === "success") {
    return "verified";
  }
  if (s === "blocked") return "blocked";
  if (s === "needs_confirmation") return "needs_confirmation";
  if (s === "ambiguous" || s === "cannot_answer") return "ambiguous";
  return "error";
}

function normalizeCheckStatus(raw: unknown): CheckStatus {
  const s = asString(raw, "skipped").toLowerCase();
  if (s === "passed" || s === "ok" || s === "pass" || s === "allowed") return "passed";
  if (s === "warning" || s === "warn") return "warning";
  if (s === "blocked" || s === "failed" || s === "fail" || s === "denied") return "blocked";
  return "skipped";
}

function normalizeTraceStatus(raw: unknown): TraceStatus {
  const s = asString(raw, "skipped").toLowerCase();
  if (s === "passed" || s === "ok" || s === "pass") return "passed";
  if (s === "warning" || s === "warn") return "warning";
  if (s === "blocked" || s === "denied") return "blocked";
  if (s === "error" || s === "failed") return "error";
  return "skipped";
}

function normalizeDialect(raw: unknown): DbDialect {
  const s = asString(raw, "sqlite").toLowerCase();
  if (s.includes("postgres")) return "postgresql";
  if (s.includes("mysql")) return "mysql";
  return "sqlite";
}

function flattenDeniedColumns(raw: unknown): string[] {
  if (Array.isArray(raw)) return asStringArray(raw);
  if (raw && typeof raw === "object") {
    const out: string[] = [];
    for (const [table, cols] of Object.entries(raw as Record<string, unknown>)) {
      for (const col of asStringArray(cols)) {
        out.push(col.includes(".") ? col : `${table}.${col}`);
      }
    }
    return out;
  }
  return [];
}

export function normalizeUser(raw: unknown): UserProfile {
  const r = asRecord(raw);
  const p = asRecord(r.permissions);
  const roleStr = asString(r.role, "viewer").toLowerCase();
  const role: UserRole =
    roleStr === "admin" || roleStr === "analyst" || roleStr === "viewer"
      ? roleStr
      : "viewer";

  const permissions: Permissions = {
    allowed_tables: asStringArray(p.allowed_tables),
    denied_columns: flattenDeniedColumns(p.denied_columns),
    can_export: Boolean(p.can_export),
    can_manage_connections: Boolean(p.can_manage_connections),
    audit_scope: asString(p.audit_scope, "self") === "tenant" ? "tenant" : "self",
    max_rows: asNumber(p.max_rows, 500),
  };

  const email = asString(r.email);
  return {
    id: asString(r.id),
    email,
    display_name: asString(r.display_name) || asString(r.name) || email || role,
    role,
    tenant_id: asString(r.tenant_id, "acme_global"),
    permissions,
  };
}

export function normalizeConnection(raw: unknown): ConnectionSummary {
  const r = asRecord(raw);
  return {
    id: asString(r.id),
    name: asString(r.name),
    dialect: normalizeDialect(r.dialect ?? r.engine),
    description:
      typeof r.description === "string"
        ? r.description
        : typeof r.database_name === "string"
          ? `Database: ${r.database_name}`
          : null,
    host_hint:
      typeof r.host_hint === "string"
        ? r.host_hint
        : typeof r.host_display === "string"
          ? r.host_display
          : null,
    is_demo: Boolean(r.is_demo),
    is_read_only: r.is_read_only !== false,
    is_default: Boolean(r.is_default ?? r.is_demo),
    created_at: typeof r.created_at === "string" ? r.created_at : undefined,
    last_tested_at: typeof r.last_tested_at === "string" ? r.last_tested_at : null,
    last_test_status:
      typeof r.last_test_status === "string"
        ? r.last_test_status
        : typeof r.status === "string"
          ? r.status
          : null,
  };
}

export function normalizeQueryResponse(rawInput: unknown): QueryResponse {
  const outer = asRecord(rawInput);
  // Some history/{id} endpoints wrap the full execution record under `.result`
  const r =
    outer.result && typeof outer.result === "object" && !Array.isArray(outer.result)
      ? { ...outer, ...asRecord(outer.result) }
      : outer;

  const columns = asStringArray(r.columns);

  const columnTypes: Record<string, string> = {};
  if (Array.isArray(r.column_types)) {
    columns.forEach((col, idx) => {
      columnTypes[col] = asString((r.column_types as unknown[])[idx], "text");
    });
  } else if (r.column_types && typeof r.column_types === "object") {
    for (const [k, v] of Object.entries(r.column_types as Record<string, unknown>)) {
      columnTypes[k] = asString(v, "text");
    }
  }

  const rows: Record<string, unknown>[] = [];
  if (Array.isArray(r.rows)) {
    for (const rowItem of r.rows) {
      if (Array.isArray(rowItem)) {
        const obj: Record<string, unknown> = {};
        columns.forEach((col, idx) => {
          obj[col] = rowItem[idx];
        });
        rows.push(obj);
      } else if (rowItem && typeof rowItem === "object") {
        rows.push(rowItem as Record<string, unknown>);
      }
    }
  }

  const valRaw = asRecord(r.validation);
  const rawChecks = Array.isArray(valRaw.checks)
    ? valRaw.checks
    : Array.isArray(valRaw.policy_checks)
      ? valRaw.policy_checks
      : [];

  const checks: ValidationCheck[] = rawChecks.map((item) => {
    const c = asRecord(item);
    return {
      name: asString(c.name ?? c.check ?? c.rule, "Policy check"),
      status: normalizeCheckStatus(c.status ?? c.outcome),
      detail: asString(c.detail ?? c.message ?? c.reason),
      rule: typeof c.rule === "string" ? c.rule : undefined,
    };
  });

  const valErrors = asStringArray(valRaw.errors);
  const validation: ValidationReport = {
    passed:
      typeof valRaw.passed === "boolean"
        ? valRaw.passed
        : normalizeStatus(r.status) === "verified",
    checks,
    referenced_tables: asStringArray(valRaw.referenced_tables ?? valRaw.tables_used),
    referenced_columns: asStringArray(valRaw.referenced_columns ?? valRaw.columns_used),
    blocked_reason:
      typeof valRaw.blocked_reason === "string"
        ? valRaw.blocked_reason
        : valErrors.length > 0
          ? valErrors.join("; ")
          : typeof r.error === "string"
            ? r.error
            : null,
    statement_type:
      typeof valRaw.statement_type === "string"
        ? valRaw.statement_type
        : typeof asRecord(valRaw.ast_summary).statement_type === "string"
          ? asString(asRecord(valRaw.ast_summary).statement_type)
          : null,
  };

  const costRaw = Object.keys(asRecord(r.cost)).length
    ? asRecord(r.cost)
    : asRecord(valRaw.cost);
  const rawLevel = asString(costRaw.level, "low").toLowerCase();
  const costLevel: CostEstimate["level"] =
    rawLevel === "low" ||
    rawLevel === "medium" ||
    rawLevel === "high" ||
    rawLevel === "blocked"
      ? rawLevel
      : "low";
  const cost: CostEstimate = {
    score: asNumber(costRaw.score, 0),
    level: costLevel,
    reasons: asStringArray(costRaw.reasons),
    explain_plan: asStringArray(costRaw.explain_plan),
    requires_confirmation: Boolean(costRaw.requires_confirmation),
  };

  const rawTrace = Array.isArray(r.trace)
    ? r.trace
    : Array.isArray(r.pipeline_trace)
      ? r.pipeline_trace
      : [];
  const trace: TraceStep[] = rawTrace.map((item, idx) => {
    const t = asRecord(item);
    return {
      step: asNumber(t.step, idx + 1),
      name: asString(t.name, `step_${idx + 1}`).replace(/_/g, " "),
      status: normalizeTraceStatus(t.status),
      duration_ms: asNumber(t.duration_ms, 0),
      detail: asString(t.detail),
    };
  });

  const injRaw = Object.keys(asRecord(r.injection)).length
    ? asRecord(r.injection)
    : asRecord(r.prompt_guard);
  const injection: InjectionReport | null = Object.keys(injRaw).length
    ? {
        flagged: Boolean(injRaw.flagged ?? injRaw.detected),
        score: asNumber(injRaw.score, 0),
        signals: asStringArray(injRaw.signals),
        action: typeof injRaw.risk === "string" ? injRaw.risk : undefined,
      }
    : null;

  const chartRaw = Object.keys(asRecord(r.chart_recommendation)).length
    ? asRecord(r.chart_recommendation)
    : asRecord(r.chart);
  const rawChartType = asString(chartRaw.recommended ?? chartRaw.type, "table").toLowerCase();
  const chartType: ChartType =
    rawChartType === "bar" ||
    rawChartType === "line" ||
    rawChartType === "area" ||
    rawChartType === "pie" ||
    rawChartType === "table"
      ? rawChartType
      : "table";
  const chart_recommendation: ChartRecommendation = {
    recommended: chartType,
    x_key: typeof chartRaw.x_key === "string" ? chartRaw.x_key : null,
    y_keys: asStringArray(chartRaw.y_keys),
    reason: typeof chartRaw.reason === "string" ? chartRaw.reason : undefined,
  };

  const metricsRaw = asRecord(r.metrics);
  return {
    id: asString(r.id, `qry_${Date.now()}`),
    question: asString(r.question),
    status: normalizeStatus(r.status),
    provider: asString(r.provider, "demo"),
    model: typeof r.model === "string" ? r.model : undefined,
    is_live_llm: Boolean(r.is_live_llm),
    connection_id: typeof r.connection_id === "string" ? r.connection_id : undefined,
    intent: typeof r.intent === "string" ? r.intent : null,
    generated_sql: typeof r.generated_sql === "string" ? r.generated_sql : null,
    executed_sql:
      typeof r.executed_sql === "string"
        ? r.executed_sql
        : typeof r.rewritten_sql === "string"
          ? r.rewritten_sql
          : typeof valRaw.rewritten_sql === "string"
            ? valRaw.rewritten_sql
            : null,
    dialect: typeof r.dialect === "string" ? r.dialect : undefined,
    columns,
    column_types: columnTypes,
    rows,
    row_count: asNumber(r.row_count, rows.length),
    truncated: Boolean(r.truncated),
    explanation: asString(r.explanation),
    ambiguity_question:
      typeof r.ambiguity_question === "string" ? r.ambiguity_question : null,
    cannot_answer_reason:
      typeof r.cannot_answer_reason === "string" ? r.cannot_answer_reason : null,
    validation,
    cost,
    injection,
    chart_recommendation,
    trace,
    metrics: {
      total_ms: asNumber(metricsRaw.total_ms ?? r.total_ms, 0),
      llm_ms: typeof metricsRaw.llm_ms === "number" ? metricsRaw.llm_ms : undefined,
      validation_ms:
        typeof metricsRaw.validation_ms === "number"
          ? metricsRaw.validation_ms
          : undefined,
      db_ms: asNumber(metricsRaw.db_ms ?? r.execution_ms, 0),
      input_tokens: asNumber(metricsRaw.input_tokens ?? r.prompt_tokens, 0),
      output_tokens: asNumber(metricsRaw.output_tokens ?? r.completion_tokens, 0),
      estimated_cost_usd: asNumber(
        metricsRaw.estimated_cost_usd ?? r.estimated_cost_usd,
        0
      ),
      correction_attempts: asNumber(
        metricsRaw.correction_attempts ?? r.correction_attempts,
        0
      ),
      cache_hit: Boolean(metricsRaw.cache_hit ?? r.cache_hit),
    },
    created_at: typeof r.created_at === "string" ? r.created_at : undefined,
  };
}

export function normalizeHistoryList(raw: unknown): HistoryListResponse {
  const arr = Array.isArray(raw)
    ? raw
    : Array.isArray(asRecord(raw).items)
      ? (asRecord(raw).items as unknown[])
      : [];
  const items: HistoryItem[] = arr.map((item) => {
    const r = asRecord(item);
    return {
      id: asString(r.id),
      question: asString(r.question),
      status: normalizeStatus(r.status),
      provider: asString(r.provider, "demo"),
      is_live_llm: Boolean(r.is_live_llm),
      connection_id: typeof r.connection_id === "string" ? r.connection_id : undefined,
      row_count: asNumber(r.row_count, 0),
      total_ms: asNumber(r.total_ms, 0),
      blocked_reason:
        typeof r.blocked_reason === "string" ? r.blocked_reason : null,
      created_at: asString(r.created_at),
      user_email: typeof r.user_email === "string" ? r.user_email : undefined,
      tenant_id: typeof r.tenant_id === "string" ? r.tenant_id : undefined,
      role: (typeof r.role === "string"
        ? r.role
        : typeof r.user_role === "string"
          ? r.user_role
          : undefined) as UserRole | undefined,
      generated_sql:
        typeof r.generated_sql === "string" ? r.generated_sql : null,
    };
  });
  return {
    items,
    total: asNumber(asRecord(raw).total, items.length),
  };
}

export function normalizeSavedQuery(raw: unknown): SavedQuery {
  const r = asRecord(raw);
  return {
    id: asString(r.id),
    title: asString(r.title),
    question: asString(r.question),
    sql:
      typeof r.sql === "string"
        ? r.sql
        : typeof r.sql_text === "string"
          ? r.sql_text
          : null,
    description: typeof r.description === "string" ? r.description : null,
    connection_id:
      typeof r.connection_id === "string" ? r.connection_id : undefined,
    created_at: asString(r.created_at),
  };
}

export function normalizeSavedList(raw: unknown): SavedQueriesResponse {
  const arr = Array.isArray(raw)
    ? raw
    : Array.isArray(asRecord(raw).items)
      ? (asRecord(raw).items as unknown[])
      : [];
  return { items: arr.map(normalizeSavedQuery) };
}

export function normalizeAuditList(raw: unknown): AuditListResponse {
  const rec = asRecord(raw);
  const arr = Array.isArray(raw)
    ? raw
    : Array.isArray(rec.items)
      ? (rec.items as unknown[])
      : Array.isArray(rec.events)
        ? (rec.events as unknown[])
        : [];
  const items: AuditEvent[] = arr.map((item) => {
    const r = asRecord(item);
    return {
      id: asString(r.id),
      event_type: asString(r.event_type, "event"),
      severity: asString(r.severity, "info"),
      actor_email:
        typeof r.actor_email === "string"
          ? r.actor_email
          : typeof r.user_email === "string"
            ? r.user_email
            : null,
      actor_id:
        typeof r.actor_id === "string"
          ? r.actor_id
          : typeof r.user_id === "string"
            ? r.user_id
            : null,
      role:
        typeof r.role === "string"
          ? r.role
          : typeof r.user_role === "string"
            ? r.user_role
            : null,
      tenant_id: typeof r.tenant_id === "string" ? r.tenant_id : null,
      action: asString(r.action, "query"),
      outcome: asString(r.outcome, "unknown"),
      details: asString(r.details ?? r.reason),
      metadata:
        r.metadata && typeof r.metadata === "object"
          ? (r.metadata as Record<string, unknown>)
          : null,
      created_at: asString(r.created_at),
    };
  });

  const rawScope = asString(rec.scope, "self");
  return {
    scope: rawScope === "tenant" ? "tenant" : "self",
    items,
    total: asNumber(rec.total, items.length),
  };
}

export function normalizeMetrics(raw: unknown): MetricsSummaryResponse {
  const r = asRecord(raw);
  const totalQueries = asNumber(r.total_queries, 0);
  const verified = asNumber(r.verified_queries ?? r.succeeded_queries, 0);
  const blocked = asNumber(r.blocked_queries, 0);
  const ambiguous = asNumber(r.ambiguous_queries, 0);
  const errors = asNumber(r.error_queries, 0);

  const rawCacheRate = asNumber(r.cache_hit_rate, 0);
  const cacheHitRate = rawCacheRate <= 1 && rawCacheRate > 0 ? rawCacheRate * 100 : rawCacheRate;

  const rawSuccessRate = asNumber(
    r.success_rate,
    totalQueries > 0 ? (verified / totalQueries) * 100 : 0
  );
  const successRate =
    rawSuccessRate <= 1 && rawSuccessRate > 0 && r.success_rate !== undefined
      ? rawSuccessRate * 100
      : rawSuccessRate;

  let statusBreakdown: MetricsBreakdownItem[] = [];
  if (Array.isArray(r.status_breakdown)) {
    statusBreakdown = r.status_breakdown.map((it) => {
      const s = asRecord(it);
      return { name: asString(s.name ?? s.status), count: asNumber(s.count, 0) };
    });
  } else if (r.status_breakdown && typeof r.status_breakdown === "object") {
    statusBreakdown = Object.entries(r.status_breakdown as Record<string, unknown>).map(
      ([name, count]) => ({ name, count: asNumber(count, 0) })
    );
  }

  let providerBreakdown: MetricsBreakdownItem[] = [];
  if (Array.isArray(r.provider_breakdown)) {
    providerBreakdown = r.provider_breakdown.map((it) => {
      const p = asRecord(it);
      return {
        name: asString(p.name ?? p.provider, "demo"),
        count: asNumber(p.count ?? p.queries, 0),
        tokens: asNumber(p.tokens, 0),
        estimated_cost_usd: asNumber(p.estimated_cost_usd ?? p.cost_usd, 0),
      };
    });
  }

  const queriesByDay: MetricsDailyPoint[] = Array.isArray(r.queries_by_day)
    ? r.queries_by_day.map((it) => {
        const d = asRecord(it);
        return {
          date: asString(d.date),
          verified: asNumber(d.verified ?? d.succeeded, 0),
          blocked: asNumber(d.blocked, 0),
          ambiguous: asNumber(d.ambiguous, 0),
          error: asNumber(d.error, 0),
        };
      })
    : [];

  const topBlocked: MetricsBreakdownItem[] = Array.isArray(r.top_blocked_reasons)
    ? r.top_blocked_reasons.map((it) => {
        const b = asRecord(it);
        return { name: asString(b.name ?? b.reason), count: asNumber(b.count, 0) };
      })
    : [];

  return {
    total_queries: totalQueries,
    verified_queries: verified,
    blocked_queries: blocked,
    ambiguous_queries: ambiguous,
    error_queries: errors,
    success_rate: successRate,
    avg_latency_ms: asNumber(r.avg_latency_ms, 0),
    p95_latency_ms:
      typeof r.p95_latency_ms === "number" ? r.p95_latency_ms : null,
    cache_hit_rate: cacheHitRate,
    total_input_tokens: asNumber(r.total_input_tokens ?? r.prompt_tokens, 0),
    total_output_tokens: asNumber(r.total_output_tokens ?? r.completion_tokens, 0),
    total_tokens: asNumber(r.total_tokens, 0),
    total_estimated_cost_usd: asNumber(
      r.total_estimated_cost_usd ?? r.estimated_cost_usd,
      0
    ),
    is_demo_telemetry:
      typeof r.is_demo_telemetry === "boolean" ? r.is_demo_telemetry : undefined,
    queries_by_day: queriesByDay,
    status_breakdown: statusBreakdown,
    provider_breakdown: providerBreakdown,
    top_blocked_reasons: topBlocked,
  };
}
