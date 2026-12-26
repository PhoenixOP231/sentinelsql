import {
  normalizeAuditList,
  normalizeConnection,
  normalizeHistoryList,
  normalizeMetrics,
  normalizeQueryResponse,
  normalizeSavedList,
  normalizeSavedQuery,
  normalizeUser,
} from "./normalize";
import type {
  AuditListResponse,
  AuthResponse,
  ConnectionCreateRequest,
  ConnectionSummary,
  ConnectionTestResult,
  DemoAccountsResponse,
  ExampleQuestion,
  ExportRequest,
  HistoryListResponse,
  MeResponse,
  MetricsSummaryResponse,
  ProvidersResponse,
  QueryRequest,
  QueryResponse,
  SaveQueryRequest,
  SavedQueriesResponse,
  SavedQuery,
  SchemaResponse,
} from "./types";

const API_BASE = "/api/v1";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let inMemoryCsrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly code?: string;
  readonly retryAfter?: string | null;

  constructor(
    status: number,
    message: string,
    options?: { code?: string; retryAfter?: string | null }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = message;
    this.code = options?.code;
    this.retryAfter = options?.retryAfter ?? null;
  }
}

export interface ApiFetchOptions extends RequestInit {
  skipCsrf?: boolean;
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const record = payload as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  if (typeof record.message === "string") return record.message;
  if (typeof record.error === "string") return record.error;
  if (Array.isArray(record.detail) && record.detail.length > 0) {
    const first = record.detail[0] as Record<string, unknown>;
    if (typeof first?.msg === "string") return first.msg;
  }
  return fallback;
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {}
): Promise<T> {
  const { skipCsrf = false, headers: customHeaders, method = "GET", ...rest } = options;
  const upperMethod = method.toUpperCase();
  const headers = new Headers(customHeaders);

  if (
    rest.body &&
    typeof rest.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  if (!skipCsrf && MUTATING_METHODS.has(upperMethod) && inMemoryCsrfToken) {
    headers.set("X-CSRF-Token", inMemoryCsrfToken);
  }

  const response = await fetch(
    path.startsWith("http") || path.startsWith(API_BASE)
      ? path
      : `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`,
    {
      ...rest,
      method: upperMethod,
      headers,
      credentials: "include",
    }
  );

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code: string | undefined;
    const contentType = response.headers.get("content-type") || "";
    try {
      if (contentType.includes("application/json")) {
        const data = (await response.json()) as Record<string, unknown>;
        message = extractErrorMessage(data, message);
        if (typeof data.code === "string") code = data.code;
      } else {
        const text = await response.text();
        if (text.trim()) message = text.slice(0, 240);
      }
    } catch {
      // Keep fallback message
    }
    throw new ApiError(response.status, message, {
      code,
      retryAfter: response.headers.get("Retry-After"),
    });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function downloadExportFile(payload: ExportRequest): Promise<void> {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (inMemoryCsrfToken) {
    headers.set("X-CSRF-Token", inMemoryCsrfToken);
  }

  const rowMatrix = payload.rows.map((row) =>
    payload.columns.map((col) => row[col] ?? null)
  );
  const safeBaseName =
    (payload.question || "sentinelsql_export")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 48) || "sentinelsql_export";

  const response = await fetch(`${API_BASE}/query/export`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify({
      format: payload.format,
      filename: safeBaseName,
      columns: payload.columns,
      rows: rowMatrix,
    }),
  });

  if (!response.ok) {
    let message = `Export failed (${response.status})`;
    try {
      const data = await response.json();
      message = extractErrorMessage(data, message);
    } catch {
      // ignore
    }
    throw new ApiError(response.status, message);
  }

  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename =
    match?.[1] || `sentinelsql-export.${payload.format === "json" ? "json" : "csv"}`;

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function extractLlmMode(raw: Record<string, unknown>): {
  llm_mode: string;
  is_live_llm: boolean;
  active_provider?: string;
} {
  const userObj =
    raw.user && typeof raw.user === "object"
      ? (raw.user as Record<string, unknown>)
      : raw;
  const nested =
    userObj.llm_mode && typeof userObj.llm_mode === "object"
      ? (userObj.llm_mode as Record<string, unknown>)
      : raw.llm_mode && typeof raw.llm_mode === "object"
        ? (raw.llm_mode as Record<string, unknown>)
        : null;
  if (nested) {
    const provider =
      typeof nested.provider === "string" ? nested.provider : "demo";
    return {
      llm_mode: provider,
      is_live_llm: Boolean(nested.is_live_llm),
      active_provider: provider,
    };
  }
  return {
    llm_mode: typeof raw.llm_mode === "string" ? raw.llm_mode : "demo",
    is_live_llm: Boolean(raw.is_live_llm),
    active_provider:
      typeof raw.active_provider === "string" ? raw.active_provider : undefined,
  };
}

export const api = {
  getMe: async (): Promise<MeResponse> => {
    const raw = await apiFetch<Record<string, unknown>>("/auth/me");
    const llm = extractLlmMode(raw);
    return {
      user: normalizeUser(raw.user ?? raw),
      csrf_token:
        typeof raw.csrf_token === "string" ? raw.csrf_token : undefined,
      ...llm,
      demo_auth_enabled:
        typeof raw.demo_auth_enabled === "boolean"
          ? raw.demo_auth_enabled
          : undefined,
    };
  },

  getDemoAccounts: async (): Promise<DemoAccountsResponse> => {
    const raw = await apiFetch<Record<string, unknown>>("/auth/demo-accounts", {
      skipCsrf: true,
    });
    const list = Array.isArray(raw.accounts) ? raw.accounts : [];
    const accounts = list.map((item) => {
      const a = item as Record<string, unknown>;
      return {
        id: typeof a.id === "string" ? a.id : undefined,
        email: String(a.email || ""),
        display_name: String(a.display_name || a.name || a.email || ""),
        role: String(a.role || "viewer") as "admin" | "analyst" | "viewer",
        tenant_id: String(a.tenant_id || "acme_global"),
      };
    });
    const tenants = Array.isArray(raw.tenants)
      ? (raw.tenants as string[])
      : Array.from(new Set(accounts.map((a) => a.tenant_id)));
    return {
      enabled: raw.enabled !== false,
      tenants: tenants.length ? tenants : ["acme_global", "nordic_retail"],
      accounts,
    };
  },

  login: async (email: string, password: string): Promise<AuthResponse> => {
    const raw = await apiFetch<Record<string, unknown>>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
      skipCsrf: true,
    });
    const llm = extractLlmMode(raw);
    return {
      user: normalizeUser(raw.user ?? raw),
      csrf_token: String(raw.csrf_token || ""),
      ...llm,
    };
  },

  demoLogin: async (role: string, tenant_id: string): Promise<AuthResponse> => {
    const raw = await apiFetch<Record<string, unknown>>("/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ role, tenant_id }),
      skipCsrf: true,
    });
    const llm = extractLlmMode(raw);
    return {
      user: normalizeUser(raw.user ?? raw),
      csrf_token: String(raw.csrf_token || ""),
      ...llm,
    };
  },

  logout: () =>
    apiFetch<{ ok?: boolean }>("/auth/logout", {
      method: "POST",
    }),

  getProviders: async (): Promise<ProvidersResponse> => {
    const raw = await apiFetch<Record<string, unknown>>("/providers");
    const list = Array.isArray(raw.providers) ? raw.providers : [];
    const providers = list.map((item) => {
      const p = item as Record<string, unknown>;
      return {
        id: String(p.id || "demo"),
        name: String(p.name || p.label || p.id || "Demo"),
        model: String(p.model || "default"),
        available: p.available !== false,
        is_live: Boolean(p.is_live ?? p.is_live_llm),
        reason: typeof p.reason === "string" ? p.reason : null,
      };
    });
    const defaultProvider =
      typeof raw.default_provider === "string" ? raw.default_provider : "demo";
    return {
      default_provider: defaultProvider,
      is_live_llm: Boolean(
        providers.find((p) => p.id === defaultProvider)?.is_live
      ),
      providers,
    };
  },

  getConnections: async (): Promise<ConnectionSummary[]> => {
    const res = await apiFetch<{ items?: unknown[]; connections?: unknown[] } | unknown[]>(
      "/connections"
    );
    const list = Array.isArray(res)
      ? res
      : res.items ?? res.connections ?? [];
    return list.map(normalizeConnection);
  },

  createConnection: async (
    data: ConnectionCreateRequest
  ): Promise<ConnectionSummary> => {
    const res = await apiFetch<Record<string, unknown>>("/connections", {
      method: "POST",
      body: JSON.stringify({
        name: data.name,
        engine: data.dialect,
        dsn: data.dsn,
      }),
    });
    return normalizeConnection(res.connection ?? res);
  },

  deleteConnection: (id: string) =>
    apiFetch<{ ok?: boolean }>(`/connections/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  testConnection: async (id: string): Promise<ConnectionTestResult> => {
    const started = typeof performance !== "undefined" ? performance.now() : Date.now();
    const res = await apiFetch<Record<string, unknown>>(
      `/connections/${encodeURIComponent(id)}/test`,
      { method: "POST" }
    );
    const elapsed =
      (typeof performance !== "undefined" ? performance.now() : Date.now()) - started;
    const ok = Boolean(res.ok);
    const statusStr = typeof res.status === "string" ? res.status : ok ? "connected" : "error";
    return {
      connection_id: typeof res.id === "string" ? res.id : id,
      ok,
      status: statusStr,
      latency_ms:
        typeof res.latency_ms === "number" ? res.latency_ms : Math.round(elapsed),
      message:
        typeof res.message === "string"
          ? res.message
          : ok
            ? "Read-only connection verified."
            : `Connection ${statusStr}.`,
      dialect: typeof res.engine === "string" ? res.engine : undefined,
      table_count:
        typeof res.table_count === "number" ? res.table_count : undefined,
    };
  },

  getSchema: async (
    connectionId?: string,
    refresh = false
  ): Promise<SchemaResponse> => {
    const params = new URLSearchParams();
    if (connectionId) params.set("connection_id", connectionId);
    if (refresh) params.set("refresh", "true");
    const qs = params.toString();
    const raw = await apiFetch<Record<string, unknown>>(
      `/schema${qs ? `?${qs}` : ""}`
    );
    const rawTables = Array.isArray(raw.tables) ? raw.tables : [];
    const tables = rawTables.map((tRaw) => {
      const t = tRaw as Record<string, unknown>;
      const rawCols = Array.isArray(t.columns) ? t.columns : [];
      const columns = rawCols.map((cRaw) => {
        const c = cRaw as Record<string, unknown>;
        return {
          name: String(c.name || ""),
          type: String(c.type || "TEXT"),
          nullable: Boolean(c.nullable),
          primary_key: Boolean(c.primary_key),
          foreign_key:
            typeof c.foreign_key === "string"
              ? c.foreign_key
              : typeof c.fk_target === "string"
                ? c.fk_target
                : null,
          description:
            typeof c.description === "string" ? c.description : null,
          is_masked: Boolean(c.is_masked ?? c.is_pii),
          is_denied: Boolean(c.is_denied),
        };
      });
      const deniedCols = Array.isArray(t.denied_columns)
        ? (t.denied_columns as string[])
        : Array.isArray(t.denied_columns_hidden)
          ? (t.denied_columns_hidden as string[])
          : [];
      return {
        name: String(t.name || ""),
        description: typeof t.description === "string" ? t.description : null,
        row_count: typeof t.row_count === "number" ? t.row_count : null,
        columns,
        denied_columns: deniedCols,
      };
    });
    const role = String(raw.role || "viewer") as "admin" | "analyst" | "viewer";
    const totalInDb =
      typeof raw.total_tables_in_db === "number"
        ? raw.total_tables_in_db
        : Math.max(tables.length, role === "viewer" ? 9 : tables.length);
    return {
      connection_id: String(raw.connection_id || connectionId || "demo"),
      dialect: String(raw.dialect || "sqlite"),
      tenant_id: String(raw.tenant_id || ""),
      role,
      cache_hit: Boolean(raw.cache_hit),
      schema_version:
        typeof raw.schema_version === "string" ? raw.schema_version : undefined,
      total_tables_in_db: totalInDb,
      restricted_table_count:
        typeof raw.restricted_table_count === "number"
          ? raw.restricted_table_count
          : Math.max(0, totalInDb - tables.length),
      tables,
      relationships: Array.isArray(raw.relationships)
        ? (raw.relationships as SchemaResponse["relationships"])
        : [],
    };
  },

  getExamples: async (): Promise<ExampleQuestion[]> => {
    const res = await apiFetch<
      { examples?: unknown[]; items?: unknown[] } | unknown[]
    >("/query/examples");
    const list = Array.isArray(res) ? res : res.examples ?? res.items ?? [];
    return list.map((item) => {
      const e = item as Record<string, unknown>;
      const category = String(e.category || "analytics");
      return {
        id: typeof e.id === "string" ? e.id : undefined,
        question: String(e.question || ""),
        category,
        description: typeof e.label === "string" ? e.label : undefined,
        is_adversarial: Boolean(e.is_adversarial ?? category === "security"),
      };
    });
  },

  runQuery: async (
    payload: QueryRequest,
    signal?: AbortSignal
  ): Promise<QueryResponse> => {
    const raw = await apiFetch<unknown>("/query", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    });
    return normalizeQueryResponse(raw);
  },

  exportQuery: downloadExportFile,

  getHistory: async (params?: {
    status?: string;
    search?: string;
    limit?: number;
  }): Promise<HistoryListResponse> => {
    const qs = new URLSearchParams();
    if (params?.status && params.status !== "all") qs.set("status", params.status);
    if (params?.search?.trim()) qs.set("search", params.search.trim());
    if (params?.limit) qs.set("limit", String(params.limit));
    const q = qs.toString();
    const raw = await apiFetch<unknown>(`/history${q ? `?${q}` : ""}`);
    return normalizeHistoryList(raw);
  },

  getHistoryItem: async (id: string): Promise<QueryResponse> => {
    const raw = await apiFetch<unknown>(`/history/${encodeURIComponent(id)}`);
    return normalizeQueryResponse(raw);
  },

  getSavedQueries: async (): Promise<SavedQueriesResponse> => {
    const raw = await apiFetch<unknown>("/saved-queries");
    return normalizeSavedList(raw);
  },

  saveQuery: async (payload: SaveQueryRequest): Promise<SavedQuery> => {
    const raw = await apiFetch<Record<string, unknown>>("/saved-queries", {
      method: "POST",
      body: JSON.stringify({
        title: payload.title.trim().slice(0, 120),
        question: payload.question.trim(),
        sql_text: (payload.sql || "").trim() || "SELECT 1",
        tags: [],
      }),
    });
    return normalizeSavedQuery(raw.item ?? raw);
  },

  deleteSavedQuery: (id: string) =>
    apiFetch<{ ok?: boolean }>(`/saved-queries/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  getAudit: async (params?: {
    event_type?: string;
    severity?: string;
    limit?: number;
  }): Promise<AuditListResponse> => {
    const qs = new URLSearchParams();
    if (params?.event_type && params.event_type !== "all") {
      qs.set("event_type", params.event_type);
    }
    if (params?.severity && params.severity !== "all") {
      qs.set("severity", params.severity);
    }
    if (params?.limit) qs.set("limit", String(params.limit));
    const q = qs.toString();
    const raw = await apiFetch<unknown>(`/audit${q ? `?${q}` : ""}`);
    return normalizeAuditList(raw);
  },

  getMetrics: async (): Promise<MetricsSummaryResponse> => {
    const raw = await apiFetch<unknown>("/metrics/summary");
    return normalizeMetrics(raw);
  },
};
