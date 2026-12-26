import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch, setCsrfToken } from "@/lib/api";
import {
  normalizeAuditList,
  normalizeMetrics,
  normalizeQueryResponse,
} from "@/lib/normalize";

describe("apiFetch", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    setCsrfToken("csrf-test-token-123");
  });

  afterEach(() => {
    setCsrfToken(null);
    vi.unstubAllGlobals();
  });

  it("sends credentials include and omits X-CSRF-Token on GET", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      })
    );

    const res = await apiFetch<{ ok: boolean }>("/health");
    expect(res.ok).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/health");
    expect(init.credentials).toBe("include");
    const headers = new Headers(init.headers);
    expect(headers.get("X-CSRF-Token")).toBeNull();
  });

  it("automatically attaches X-CSRF-Token header on POST/PUT/PATCH/DELETE", async () => {
    for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
      fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      );

      await apiFetch("/test", {
        method,
        body: method === "DELETE" ? undefined : JSON.stringify({ x: 1 }),
      });

      const [, init] = fetchMock.mock.calls[fetchMock.mock.calls.length - 1] as [
        string,
        RequestInit,
      ];
      expect(init.credentials).toBe("include");
      const headers = new Headers(init.headers);
      expect(headers.get("X-CSRF-Token")).toBe("csrf-test-token-123");
    }
  });

  it("raises typed ApiError with server detail and status", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "CSRF validation failed" }), {
        status: 403,
        headers: { "content-type": "application/json" },
      })
    );

    await expect(
      apiFetch("/query", { method: "POST", body: JSON.stringify({}) })
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 403,
      detail: "CSRF validation failed",
    } satisfies Partial<ApiError>);
  });

  it("normalizes backend FastAPI query, audit, and metrics shapes cleanly", () => {
    const q = normalizeQueryResponse({
      id: "qry_abc123",
      status: "succeeded",
      question: "Top products",
      provider: "demo",
      is_live_llm: false,
      generated_sql: "SELECT name, revenue FROM products",
      rewritten_sql:
        "SELECT name, revenue FROM products WHERE tenant_id = :__sentinel_tenant_id LIMIT 500",
      columns: ["name", "revenue"],
      column_types: ["string", "number"],
      rows: [["Widget", 12500]],
      execution_ms: 4.2,
      total_ms: 12.5,
      prompt_tokens: 120,
      completion_tokens: 45,
      estimated_cost_usd: 0.0001,
      chart: {
        type: "bar",
        x_key: "name",
        y_keys: ["revenue"],
        reason: "Categorical comparison",
      },
      prompt_guard: { detected: false, score: 0, signals: [], risk: "low" },
      validation: {
        passed: true,
        tables_used: ["products"],
        columns_used: ["name", "revenue"],
        policy_checks: [{ check: "read_only", status: "ok", detail: "SELECT only" }],
        cost: { level: "low", score: 12, requires_confirmation: false, reasons: [], explain_plan: ["SCAN products"] },
      },
      pipeline_trace: [
        { step: 1, name: "input_validation", status: "ok", duration_ms: 0.2, detail: "ok" },
      ],
    });

    expect(q.status).toBe("verified");
    expect(q.executed_sql).toContain("__sentinel_tenant_id");
    expect(q.rows).toEqual([{ name: "Widget", revenue: 12500 }]);
    expect(q.column_types).toEqual({ name: "string", revenue: "number" });
    expect(q.chart_recommendation.recommended).toBe("bar");
    expect(q.metrics.input_tokens).toBe(120);
    expect(q.trace[0].status).toBe("passed");
    expect(q.validation.checks[0].status).toBe("passed");

    const m = normalizeMetrics({
      total_queries: 10,
      succeeded_queries: 8,
      blocked_queries: 2,
      cache_hit_rate: 0.25,
      status_breakdown: { succeeded: 8, blocked: 2 },
      provider_breakdown: [{ provider: "demo", queries: 10, tokens: 500, cost_usd: 0 }],
    });
    expect(m.verified_queries).toBe(8);
    expect(m.cache_hit_rate).toBe(25);
    expect(m.success_rate).toBe(80);
    expect(m.status_breakdown).toHaveLength(2);
    expect(m.provider_breakdown[0].name).toBe("demo");

    const a = normalizeAuditList({
      scope: "tenant",
      items: [
        {
          id: "aud_1",
          event_type: "sql_policy_violation",
          severity: "high",
          user_email: "analyst@acme.demo",
          user_role: "analyst",
          action: "query",
          outcome: "blocked",
          reason: "DDL denied",
          created_at: "2026-12-26T00:00:00Z",
        },
      ],
    });
    expect(a.scope).toBe("tenant");
    expect(a.items[0].details).toBe("DDL denied");
    expect(a.items[0].actor_email).toBe("analyst@acme.demo");
  });
});
