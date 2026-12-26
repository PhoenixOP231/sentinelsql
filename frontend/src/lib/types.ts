export type UserRole = "admin" | "analyst" | "viewer";
export type TenantId = "acme_global" | "nordic_retail" | string;
export type QueryStatus =
  | "verified"
  | "blocked"
  | "needs_confirmation"
  | "ambiguous"
  | "error";
export type CostLevel = "low" | "medium" | "high" | "blocked";
export type ChartType = "bar" | "line" | "area" | "pie" | "table";
export type DbDialect = "sqlite" | "postgresql" | "mysql";
export type CheckStatus = "passed" | "blocked" | "warning" | "skipped";
export type TraceStatus = "passed" | "warning" | "blocked" | "skipped" | "error";

export interface Permissions {
  allowed_tables: string[];
  denied_columns: string[];
  can_export: boolean;
  can_manage_connections: boolean;
  audit_scope: "tenant" | "self" | string;
  max_rows: number;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  tenant_id: TenantId;
  permissions: Permissions;
}

export interface AuthResponse {
  user: UserProfile;
  csrf_token: string;
  llm_mode: string;
  is_live_llm: boolean;
  active_provider?: string;
}

export interface MeResponse {
  user: UserProfile;
  csrf_token?: string;
  llm_mode: string;
  is_live_llm: boolean;
  active_provider?: string;
  demo_auth_enabled?: boolean;
}

export interface DemoAccount {
  id?: string;
  email: string;
  display_name: string;
  role: UserRole;
  tenant_id: TenantId;
  allowed_tables?: string[];
  denied_columns?: string[];
  can_export?: boolean;
  description?: string;
}

export interface DemoAccountsResponse {
  enabled: boolean;
  tenants: string[];
  accounts: DemoAccount[];
}

export interface ProviderInfo {
  id: string;
  name: string;
  model: string;
  available: boolean;
  is_live: boolean;
  requires_api_key?: boolean;
  reason?: string | null;
}

export interface ProvidersResponse {
  default_provider: string;
  is_live_llm: boolean;
  providers: ProviderInfo[];
}

export interface ConnectionSummary {
  id: string;
  name: string;
  dialect: DbDialect;
  description?: string | null;
  host_hint?: string | null;
  is_demo: boolean;
  is_read_only: boolean;
  is_default?: boolean;
  created_at?: string;
  last_tested_at?: string | null;
  last_test_status?: string | null;
}

export interface ConnectionCreateRequest {
  name: string;
  dialect: DbDialect;
  dsn: string;
  description?: string;
}

export interface ConnectionTestResult {
  connection_id?: string;
  ok: boolean;
  status: string;
  latency_ms: number;
  message: string;
  dialect?: string;
  table_count?: number;
}

export interface SchemaColumn {
  name: string;
  type: string;
  nullable: boolean;
  primary_key: boolean;
  foreign_key?: string | null;
  description?: string | null;
  is_masked?: boolean;
  is_denied?: boolean;
}

export interface SchemaRelationship {
  from_table: string;
  from_column: string;
  to_table: string;
  to_column: string;
}

export interface SchemaTable {
  name: string;
  description?: string | null;
  row_count?: number | null;
  columns: SchemaColumn[];
  denied_columns?: string[];
}

export interface SchemaResponse {
  connection_id: string;
  dialect: string;
  tenant_id: string;
  role: UserRole;
  cache_hit: boolean;
  schema_version?: string;
  total_tables_in_db?: number;
  restricted_table_count?: number;
  tables: SchemaTable[];
  relationships: SchemaRelationship[];
}

export interface ExampleQuestion {
  id?: string;
  question: string;
  category: string;
  description?: string;
  is_adversarial?: boolean;
}

export interface ValidationCheck {
  name: string;
  status: CheckStatus;
  detail: string;
  rule?: string;
}

export interface ValidationReport {
  passed: boolean;
  checks: ValidationCheck[];
  referenced_tables: string[];
  referenced_columns: string[];
  blocked_reason?: string | null;
  statement_type?: string | null;
}

export interface CostEstimate {
  score: number;
  level: CostLevel;
  reasons: string[];
  explain_plan: string[];
  requires_confirmation: boolean;
}

export interface TraceStep {
  step: number;
  name: string;
  status: TraceStatus;
  duration_ms: number;
  detail: string;
}

export interface InjectionReport {
  flagged: boolean;
  score: number;
  signals: string[];
  action?: string;
}

export interface ChartRecommendation {
  recommended: ChartType;
  available?: ChartType[];
  x_key?: string | null;
  y_keys?: string[];
  reason?: string;
}

export interface QueryMetrics {
  total_ms: number;
  llm_ms?: number;
  validation_ms?: number;
  db_ms?: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  correction_attempts: number;
  cache_hit?: boolean;
}

export interface QueryRequest {
  question: string;
  connection_id?: string;
  provider?: string;
  confirm_high_cost?: boolean;
  max_rows?: number;
}

export interface QueryResponse {
  id: string;
  question: string;
  status: QueryStatus;
  provider: string;
  model?: string;
  is_live_llm: boolean;
  connection_id?: string;
  intent?: string | null;
  generated_sql?: string | null;
  executed_sql?: string | null;
  dialect?: string;
  columns: string[];
  column_types: Record<string, string>;
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  explanation: string;
  ambiguity_question?: string | null;
  cannot_answer_reason?: string | null;
  validation: ValidationReport;
  cost: CostEstimate;
  injection?: InjectionReport | null;
  chart_recommendation: ChartRecommendation;
  trace: TraceStep[];
  metrics: QueryMetrics;
  created_at?: string;
}

export interface ExportRequest {
  history_id?: string;
  sql?: string;
  question?: string;
  columns: string[];
  rows: Record<string, unknown>[];
  format: "csv" | "json";
}

export interface HistoryItem {
  id: string;
  question: string;
  status: QueryStatus;
  provider: string;
  is_live_llm: boolean;
  connection_id?: string;
  row_count: number;
  total_ms: number;
  cost_level?: CostLevel;
  blocked_reason?: string | null;
  created_at: string;
  user_email?: string;
  tenant_id?: string;
  role?: UserRole;
  generated_sql?: string | null;
}

export interface HistoryListResponse {
  items: HistoryItem[];
  total: number;
}

export interface SavedQuery {
  id: string;
  title: string;
  question: string;
  sql?: string | null;
  description?: string | null;
  connection_id?: string;
  created_at: string;
}

export interface SavedQueriesResponse {
  items: SavedQuery[];
}

export interface SaveQueryRequest {
  title: string;
  question: string;
  sql?: string | null;
  description?: string;
  connection_id?: string;
}

export interface AuditEvent {
  id: string;
  event_type: string;
  severity: "info" | "warning" | "high" | "critical" | string;
  actor_email?: string | null;
  actor_id?: string | null;
  role?: string | null;
  tenant_id?: string | null;
  action: string;
  outcome: string;
  details: string;
  metadata?: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditListResponse {
  scope: "tenant" | "self" | string;
  items: AuditEvent[];
  total: number;
}

export interface MetricsDailyPoint {
  date: string;
  verified: number;
  blocked: number;
  ambiguous: number;
  needs_confirmation?: number;
  error: number;
  total?: number;
}

export interface MetricsBreakdownItem {
  name: string;
  count: number;
  tokens?: number;
  estimated_cost_usd?: number;
}

export interface MetricsSummaryResponse {
  total_queries: number;
  verified_queries: number;
  blocked_queries: number;
  ambiguous_queries: number;
  error_queries: number;
  success_rate: number;
  avg_latency_ms: number;
  p95_latency_ms?: number | null;
  cache_hit_rate: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_estimated_cost_usd: number;
  is_demo_telemetry?: boolean;
  queries_by_day: MetricsDailyPoint[];
  status_breakdown: MetricsBreakdownItem[];
  provider_breakdown: MetricsBreakdownItem[];
  top_blocked_reasons: MetricsBreakdownItem[];
}
