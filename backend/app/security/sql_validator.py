from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError, ParseError
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.db.schema_meta import DEMO_SCHEMA_MAP, LARGE_TABLES, TENANT_SCOPED_TABLES
from app.security.rbac import RolePolicy

TENANT_PARAM_NAME = "__sentinel_tenant_id"

# Strictly allowlisted top-level statement types
_ALLOWED_ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except)

# Explicitly forbidden AST node types anywhere in the query tree
_FORBIDDEN_NODE_NAMES = (
    "Insert",
    "Update",
    "Delete",
    "Drop",
    "Alter",
    "AlterColumn",
    "AlterRename",
    "Create",
    "TruncateTable",
    "Command",
    "Grant",
    "Revoke",
    "Merge",
    "Replace",
    "Copy",
    "Set",
    "Use",
    "Pragma",
    "Attach",
    "Detach",
    "LoadData",
    "Show",
    "Describe",
    "Analyze",
    "Transaction",
    "Commit",
    "Rollback",
    "Lock",
    "Into",
    "Execute",
    "CurrentVersion",
    "CurrentUser",
    "SessionUser",
    "SystemUser",
    "Returning",
    "Parameter",
)
_FORBIDDEN_NODE_TYPES = tuple(getattr(exp, name) for name in _FORBIDDEN_NODE_NAMES if hasattr(exp, name))

# Blocked system catalogs and metadata schemas
BLOCKED_SCHEMAS: frozenset[str] = frozenset(
    {
        "information_schema",
        "pg_catalog",
        "pg_toast",
        "mysql",
        "performance_schema",
        "sys",
        "temp",
    }
)
BLOCKED_TABLES: frozenset[str] = frozenset(
    {
        "sqlite_master",
        "sqlite_schema",
        "sqlite_temp_master",
        "sqlite_temp_schema",
        "sqlite_sequence",
        "sqlite_stat1",
        "sqlite_stat2",
        "sqlite_stat3",
        "sqlite_stat4",
        "pg_shadow",
        "pg_authid",
        "pg_roles",
        "pg_user",
        "pg_stat_activity",
    }
)
ALLOWED_SCHEMAS: frozenset[str] = frozenset({"", "main", "public"})

# Safe callable function names (uppercase). Used for Anonymous nodes AND sql_name check.
SAFE_FUNCTION_NAMES: frozenset[str] = frozenset(
    {
        "COUNT",
        "SUM",
        "AVG",
        "MIN",
        "MAX",
        "ROUND",
        "ABS",
        "COALESCE",
        "IFNULL",
        "NULLIF",
        "LOWER",
        "UPPER",
        "LENGTH",
        "CHAR_LENGTH",
        "TRIM",
        "LTRIM",
        "RTRIM",
        "SUBSTR",
        "SUBSTRING",
        "CONCAT",
        "CAST",
        "TRY_CAST",
        "DATE",
        "DATETIME",
        "STRFTIME",
        "TIME_TO_STR",
        "STR_TO_TIME",
        "TS_OR_DS_TO_DATE",
        "TS_OR_DS_TO_TIMESTAMP",
        "DATE_TRUNC",
        "DATE_ADD",
        "DATE_SUB",
        "DATE_DIFF",
        "DATEDIFF",
        "EXTRACT",
        "YEAR",
        "MONTH",
        "DAY",
        "JULIANDAY",
        "CURRENT_DATE",
        "CURRENT_TIMESTAMP",
        "LAG",
        "LEAD",
        "ROW_NUMBER",
        "RANK",
        "DENSE_RANK",
        "NTILE",
        "FIRST_VALUE",
        "LAST_VALUE",
        "PERCENT_RANK",
        "CUME_DIST",
        "POW",
        "POWER",
        "SQRT",
        "CEIL",
        "CEILING",
        "FLOOR",
        "MOD",
        "IF",
        "IFF",
        "CASE",
        "INSTR",
        "REPLACE",
        "GROUP_CONCAT",
        "TOTAL",
        "TYPEOF",
    }
)

# Safe typed SQLGlot Func subclasses (operators/connectors/predicates are skipped separately).
_SAFE_FUNC_CLASS_NAMES = (
    "Count",
    "Sum",
    "Avg",
    "Min",
    "Max",
    "Round",
    "Abs",
    "Coalesce",
    "Nullif",
    "Lower",
    "Upper",
    "Length",
    "Trim",
    "Substring",
    "Concat",
    "Cast",
    "TryCast",
    "Date",
    "StrToTime",
    "TimeToStr",
    "DateTrunc",
    "DateAdd",
    "DateSub",
    "DateDiff",
    "Extract",
    "Year",
    "Month",
    "Day",
    "CurrentDate",
    "CurrentTimestamp",
    "TsOrDsToDate",
    "TsOrDsToTimestamp",
    "StrToDate",
    "Lag",
    "Lead",
    "RowNumber",
    "Rank",
    "DenseRank",
    "Ntile",
    "FirstValue",
    "LastValue",
    "PercentRank",
    "CumeDist",
    "Pow",
    "Sqrt",
    "Ceil",
    "Floor",
    "Mod",
    "If",
    "Case",
    "StrPosition",
    "GroupConcat",
    "Replace",
)
_SAFE_FUNC_TYPES = tuple(getattr(exp, n) for n in _SAFE_FUNC_CLASS_NAMES if hasattr(exp, n))

# Non-callable expression nodes that inherit from Func in SQLGlot v30
_NON_CALLABLE_SKIP_TYPES = (
    exp.Binary,
    exp.Connector,
    exp.Unary,
    exp.Predicate,
    exp.Boolean,
    exp.Null,
    exp.Literal,
    exp.Paren,
    exp.In,
    exp.Between,
    exp.Is,
    exp.Exists,
)

_MAX_CTES = 6
_MAX_SUBQUERY_DEPTH = 5
MAX_OFFSET = 10000
_LEADING_WILDCARD_RE = re.compile(r"LIKE\s+'%", re.IGNORECASE)
_NESTED_QUERY_TYPES = (exp.Select, exp.Subquery, exp.Union, exp.Intersect, exp.Except)
_EXTRA_CLAUSE_TYPES = (
    exp.Having,
    exp.Order,
    exp.Group,
    exp.Where,
    exp.Qualify,
    exp.Filter,
    exp.Window,
)


@dataclass(slots=True)
class CostEstimate:
    level: Literal["low", "medium", "high", "blocked"]
    score: int
    requires_confirmation: bool
    reasons: list[str] = field(default_factory=list)
    explain_plan: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "level": self.level,
            "score": self.score,
            "requires_confirmation": self.requires_confirmation,
            "reasons": self.reasons,
            "explain_plan": self.explain_plan,
        }


@dataclass(slots=True)
class ValidationResult:
    passed: bool
    sanitized_sql: str | None = None
    rewritten_sql: str | None = None
    tables_used: list[str] = field(default_factory=list)
    columns_used: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ast_summary: dict[str, object] = field(default_factory=dict)
    policy_checks: list[dict[str, str]] = field(default_factory=list)
    cost: CostEstimate | None = None
    tenant_injected_scopes: int = 0
    limit_applied: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "sanitized_sql": self.sanitized_sql,
            "rewritten_sql": self.rewritten_sql,
            "tables_used": self.tables_used,
            "columns_used": self.columns_used,
            "errors": self.errors,
            "warnings": self.warnings,
            "ast_summary": self.ast_summary,
            "policy_checks": self.policy_checks,
            "cost": self.cost.to_dict() if self.cost else None,
            "tenant_injected_scopes": self.tenant_injected_scopes,
            "limit_applied": self.limit_applied,
        }


def _has_mysql_hash_comment(sql: str) -> bool:
    """Detect MySQL '#' line comments outside quoted string/identifier literals."""
    quote: str | None = None
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if quote is not None:
            if ch == "\\" and quote != "`" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                if i + 1 < n and sql[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            quote = ch
        elif ch == "#":
            return True
        i += 1
    return False


def _reject_comments_and_controls(sql: str, dialect: str = "sqlite") -> str | None:
    if "\x00" in sql:
        return "Query contains forbidden null byte."
    if "--" in sql or "/*" in sql or "*/" in sql:
        return "SQL comments (-- or /* */) are disallowed by security policy."
    if dialect == "mysql" and _has_mysql_hash_comment(sql):
        return "MySQL '#' line comments are disallowed by security policy."
    return None


def _subquery_depth(node: exp.Expr, current: int = 0) -> int:
    max_depth = current
    for child in node.iter_expressions():
        next_depth = current + 1 if isinstance(child, exp.Subquery) else current
        child_depth = _subquery_depth(child, next_depth)
        if child_depth > max_depth:
            max_depth = child_depth
    return max_depth


def _validate_function_node(node: exp.Expr) -> str | None:
    """Fail-closed check on callable SQL functions."""
    if isinstance(node, exp.Anonymous):
        fn_name = (node.name or "").upper()
        if not fn_name or fn_name not in SAFE_FUNCTION_NAMES:
            return f"Blocked disallowed or unknown function: {fn_name or 'UNKNOWN'}()."
        return None

    if isinstance(node, _NON_CALLABLE_SKIP_TYPES):
        return None

    if isinstance(node, exp.Func):
        if isinstance(node, _SAFE_FUNC_TYPES):
            return None
        # Special guard for Window-only / Replace-like ambiguity: check sql_name
        sql_name = node.sql_name().upper() if hasattr(node, "sql_name") else ""
        if sql_name in SAFE_FUNCTION_NAMES and type(node).__name__ not in {
            "CurrentVersion",
            "CurrentUser",
            "SessionUser",
            "SystemUser",
            "Anonymous",
        }:
            return None
        return f"Blocked non-allowlisted SQL function expression: {type(node).__name__} ({sql_name or 'unknown'})."
    return None


def _check_select_star_on_denied_cols(
    scope: Scope,
    table_lookup: dict[str, str],
    policy: RolePolicy,
) -> list[str]:
    """Block SELECT * / t.* if any targeted table contains denied columns for this role."""
    errors: list[str] = []
    select = scope.expression
    if not isinstance(select, exp.Select):
        return errors

    for proj in select.expressions:
        if isinstance(proj, exp.Star):
            # Unqualified SELECT * — check every physical source table in this scope
            for alias_or_name, real_table in table_lookup.items():
                denied = policy.denied_columns_for(real_table)
                if denied:
                    errors.append(
                        f"SELECT * is blocked on table '{real_table}' (alias '{alias_or_name}') "
                        f"because role '{policy.name}' cannot access restricted columns: "
                        f"{', '.join(sorted(denied))}. Select permitted columns explicitly."
                    )
        elif isinstance(proj, exp.Column) and proj.is_star:
            qualifier = (proj.table or "").lower()
            real_table = table_lookup.get(qualifier)
            if real_table:
                denied = policy.denied_columns_for(real_table)
                if denied:
                    errors.append(
                        f"SELECT {qualifier}.* is blocked because role '{policy.name}' cannot access "
                        f"restricted columns on '{real_table}': {', '.join(sorted(denied))}."
                    )
            else:
                # Could reference a CTE or subquery — check if any underlying table has denied cols
                for src_table in set(table_lookup.values()):
                    denied = policy.denied_columns_for(src_table)
                    if denied:
                        errors.append(
                            f"Wildcard projection '{proj.sql()}' is blocked in scope containing "
                            f"restricted table '{src_table}'."
                        )
    return errors


def _extract_table_alias_info(source: exp.Table, source_name: str) -> tuple[str, bool]:
    """Preserve original identifier case and quoting for PostgreSQL/mixed-case aliases."""
    alias_node = source.args.get("alias")
    if isinstance(alias_node, exp.TableAlias) and isinstance(alias_node.this, exp.Identifier):
        return alias_node.this.name, bool(alias_node.this.quoted)
    if isinstance(source.this, exp.Identifier):
        return source.this.name, bool(source.this.quoted)
    return source_name, False


def _iter_scope_nodes(root: exp.Expr, target_types: tuple[type[exp.Expr], ...]):
    """Yield nodes matching target_types inside root without entering nested query scopes."""
    stack: list[exp.Expr] = list(root.iter_expressions())
    while stack:
        node = stack.pop()
        if isinstance(node, _NESTED_QUERY_TYPES):
            continue
        if isinstance(node, target_types):
            yield node
        stack.extend(node.iter_expressions())


def _iter_scope_columns(root: exp.Expr):
    """Yield every exp.Column inside root without descending into nested query scopes."""
    stack: list[exp.Expr] = [root]
    while stack:
        node = stack.pop()
        if node is not root and isinstance(node, _NESTED_QUERY_TYPES):
            continue
        if isinstance(node, exp.Column) and not node.is_star:
            yield node
            continue
        stack.extend(node.iter_expressions())


def _unwrap_paren(node: exp.Expr) -> exp.Expr:
    while isinstance(node, exp.Paren):
        node = node.this
    return node


def _has_cross_table_eq(
    on_expr: exp.Expr,
    table_lookup: dict[str, str],
    schema_map: dict[str, frozenset[str]],
) -> bool:
    """Require at least one top-level AND-conjuncted EQ joining columns from distinct tables/aliases."""
    expr = _unwrap_paren(on_expr)
    if isinstance(expr, exp.And):
        return _has_cross_table_eq(expr.this, table_lookup, schema_map) or _has_cross_table_eq(
            expr.expression, table_lookup, schema_map
        )
    if not isinstance(expr, exp.EQ):
        return False
    left = _unwrap_paren(expr.this)
    right = _unwrap_paren(expr.expression)
    if not (isinstance(left, exp.Column) and isinstance(right, exp.Column)):
        return False
    lt = (left.table or "").lower()
    rt = (right.table or "").lower()
    if lt and rt:
        return lt != rt
    if lt or rt:
        q_tbl = lt or rt
        unq_col = (right.name if lt else left.name).lower()
        return any(
            alias != q_tbl and unq_col in schema_map.get(real_tbl, frozenset())
            for alias, real_tbl in table_lookup.items()
        )
    lc = (left.name or "").lower()
    rc = (right.name or "").lower()
    if not lc or not rc or lc == rc:
        return False
    l_tables = {alias for alias, real_tbl in table_lookup.items() if lc in schema_map.get(real_tbl, frozenset())}
    r_tables = {alias for alias, real_tbl in table_lookup.items() if rc in schema_map.get(real_tbl, frozenset())}
    return any(a != b for a in l_tables for b in r_tables)


def _validate_column_ref(
    col: exp.Column,
    *,
    scope: Scope,
    scope_table_maps: dict[int, dict[str, str]],
    schema_map: dict[str, frozenset[str]],
    policy: RolePolicy,
    columns_used_set: set[str],
    errors: list[str],
    context_label: str = "",
) -> None:
    if col.is_star:
        return
    col_name = (col.name or "").lower()
    qualifier = (col.table or "").lower()
    if not col_name:
        return
    if col_name == TENANT_PARAM_NAME:
        errors.append("Forbidden reference to internal tenant parameter.")
        return

    suffix = f" ({context_label})" if context_label else ""
    if qualifier:
        # Resolve qualifier in current scope, then parent scopes (correlated subqueries)
        cur: Scope | None = scope
        real_table: str | None = None
        while cur is not None:
            tmap = scope_table_maps.get(id(cur), {})
            if qualifier in tmap:
                real_table = tmap[qualifier]
                break
            cur = cur.parent
        if real_table is not None:
            if col_name not in schema_map.get(real_table, frozenset()):
                errors.append(f"Column '{real_table}.{col_name}' does not exist.")
                return
            if not policy.is_column_allowed(real_table, col_name):
                errors.append(
                    f"RBAC denied: role '{policy.name}' cannot access restricted column "
                    f"'{real_table}.{col_name}'{suffix}."
                )
                return
            columns_used_set.add(f"{real_table}.{col_name}")
    else:
        # Unqualified column: check against all physical tables in this scope (and ancestors if no local match)
        tmap = scope_table_maps.get(id(scope), {})
        scope_physical_tables = list(dict.fromkeys(tmap.values()))
        matching_tables = [t for t in scope_physical_tables if col_name in schema_map.get(t, frozenset())]
        if not matching_tables:
            cur = scope.parent
            while cur is not None and not matching_tables:
                pmap = scope_table_maps.get(id(cur), {})
                matching_tables = [
                    t for t in dict.fromkeys(pmap.values()) if col_name in schema_map.get(t, frozenset())
                ]
                cur = cur.parent
        for t in matching_tables:
            if not policy.is_column_allowed(t, col_name):
                errors.append(
                    f"RBAC denied: role '{policy.name}' cannot access restricted column "
                    f"'{t}.{col_name}' (including in filters, joins, or sorting){suffix}."
                )
            else:
                columns_used_set.add(f"{t}.{col_name}")


def _inject_tenant_predicate(
    select: exp.Select,
    source_alias: str,
    *,
    alias_quoted: bool = False,
) -> None:
    """Inject (<alias>.tenant_id = :__sentinel_tenant_id) AND (<existing_where>)."""
    tenant_col = exp.Column(
        this=exp.to_identifier("tenant_id", quoted=False),
        table=exp.to_identifier(source_alias, quoted=alias_quoted),
    )
    # Use exp.Var so sqlite, postgres, and mysql all emit SQLAlchemy named bind ':__sentinel_tenant_id'
    tenant_pred = exp.EQ(
        this=tenant_col,
        expression=exp.Var(this=f":{TENANT_PARAM_NAME}"),
    )
    existing_where = select.args.get("where")
    if existing_where is None:
        select.set("where", exp.Where(this=tenant_pred))
    else:
        existing_cond = existing_where.this
        # Wrap existing condition in Paren to defeat OR 1=1 precedence bypasses!
        wrapped_existing = existing_cond if isinstance(existing_cond, exp.Paren) else exp.Paren(this=existing_cond)
        combined = exp.and_(wrapped_existing, tenant_pred)
        select.set("where", exp.Where(this=combined))


def _clamp_outer_limit(ast: exp.Expr, max_rows: int) -> tuple[exp.Expr, int]:
    """Clamp outer query LIMIT to max_rows (adding one if missing)."""
    existing_limit = ast.args.get("limit")
    applied = max_rows
    if isinstance(existing_limit, exp.Limit) and isinstance(existing_limit.expression, exp.Literal):
        try:
            requested = int(existing_limit.expression.this)
            applied = max_rows if requested < 0 else min(requested, max_rows)
        except ValueError:
            applied = max_rows
    ast.set("limit", exp.Limit(expression=exp.Literal.number(applied)))
    return ast, applied


def estimate_query_cost(
    ast: exp.Expr,
    *,
    tables_used: list[str],
    subquery_depth: int,
    cte_count: int,
    high_cost_threshold: int = 60,
    explain_plan: list[str] | None = None,
) -> CostEstimate:
    """Compute structural + EXPLAIN-based complexity score (0-100)."""
    score = 5
    reasons: list[str] = []

    join_count = sum(1 for _ in ast.find_all(exp.Join))
    if len(tables_used) > 2:
        pts = (len(tables_used) - 2) * 8
        score += pts
        reasons.append(f"Joins across {len(tables_used)} tables (+{pts})")

    if join_count > 0:
        pts = join_count * 7
        score += pts
        reasons.append(f"{join_count} JOIN clause(s) (+{pts})")

    if subquery_depth > 0:
        pts = subquery_depth * 10
        score += pts
        reasons.append(f"Subquery depth {subquery_depth} (+{pts})")

    if cte_count > 0:
        pts = cte_count * 6
        score += pts
        reasons.append(f"{cte_count} CTE(s) (+{pts})")

    has_select_star = any(isinstance(n, exp.Star) for n in ast.walk() if not isinstance(n.parent, exp.Count))
    if has_select_star:
        score += 10
        reasons.append("Broad SELECT * projection (+10)")

    sql_text = ast.sql()
    if _LEADING_WILDCARD_RE.search(sql_text):
        score += 15
        reasons.append("Leading-wildcard LIKE scan (+15)")

    if list(ast.find_all(exp.Group)):
        score += 6
        reasons.append("GROUP BY aggregation (+6)")
    if list(ast.find_all(exp.Order)):
        score += 4
        reasons.append("ORDER BY sorting (+4)")
    if any(isinstance(s, exp.Select) and s.args.get("distinct") for s in ast.find_all(exp.Select)):
        score += 6
        reasons.append("DISTINCT deduplication (+6)")

    # Missing selective WHERE beyond injected tenant predicate on large tables
    large_touched = [t for t in tables_used if t in LARGE_TABLES]
    if large_touched:
        has_extra_filter = False
        for sel in ast.find_all(exp.Select):
            w = sel.args.get("where")
            if w and TENANT_PARAM_NAME not in w.sql():
                has_extra_filter = True
                break
            if w and ("AND" in w.sql().upper() and len(w.sql()) > 55):
                has_extra_filter = True
                break
        if not has_extra_filter and join_count >= 2:
            score += 22
            reasons.append(f"Unfiltered multi-join over large tables ({', '.join(large_touched)}) (+22)")
        elif not has_extra_filter and len(large_touched) >= 2:
            score += 14
            reasons.append(f"No selective filter on large tables ({', '.join(large_touched)}) (+14)")

    # EXPLAIN QUERY PLAN scan penalties
    plan_lines = list(explain_plan or [])
    scan_count = sum(1 for line in plan_lines if "SCAN " in line.upper() and "USING INDEX" not in line.upper())
    if scan_count >= 3:
        score += 20
        reasons.append(f"EXPLAIN reports {scan_count} full table scans (+20)")
    elif scan_count >= 2:
        score += 10
        reasons.append(f"EXPLAIN reports {scan_count} full table scans (+10)")

    # Very high fan-out (e.g. 4+ joins) naturally crosses threshold
    score = min(100, max(0, score))
    if score >= high_cost_threshold:
        level: Literal["low", "medium", "high", "blocked"] = "high"
    elif score >= 35:
        level = "medium"
    else:
        level = "low"

    return CostEstimate(
        level=level,
        score=score,
        requires_confirmation=score >= high_cost_threshold,
        reasons=reasons,
        explain_plan=plan_lines,
    )


def validate_and_rewrite_sql(
    raw_sql: str,
    *,
    policy: RolePolicy,
    dialect: str = "sqlite",
    known_tables: dict[str, frozenset[str]] | None = None,
    tenant_scoped_tables: frozenset[str] | None = None,
    max_rows: int = 500,
    max_query_length: int = 10000,
    high_cost_threshold: int = 60,
    inject_tenant: bool = True,
) -> ValidationResult:
    """Parse, validate, enforce RBAC & policies, inject tenant isolation, and clamp LIMIT."""
    checks: list[dict[str, str]] = []
    errors: list[str] = []
    warnings: list[str] = []

    schema_map = known_tables or {name: meta.column_names for name, meta in DEMO_SCHEMA_MAP.items()}
    tenant_tables = tenant_scoped_tables if tenant_scoped_tables is not None else TENANT_SCOPED_TABLES

    sql = (raw_sql or "").strip()
    if not sql:
        return ValidationResult(
            passed=False,
            errors=["SQL query is empty."],
            policy_checks=[{"check": "non_empty", "status": "fail", "detail": "Empty SQL"}],
        )
    if len(sql) > max_query_length:
        return ValidationResult(
            passed=False,
            errors=[f"SQL query exceeds maximum allowed length ({max_query_length} characters)."],
            policy_checks=[{"check": "length_limit", "status": "fail", "detail": f"len={len(sql)}"}],
        )

    read_dialect = dialect if dialect in {"sqlite", "postgres", "mysql"} else "sqlite"
    comment_err = _reject_comments_and_controls(sql, dialect=read_dialect)
    if comment_err:
        return ValidationResult(
            passed=False,
            errors=[comment_err],
            policy_checks=[{"check": "comment_and_control_filter", "status": "fail", "detail": comment_err}],
        )
    checks.append({"check": "input_hygiene", "status": "pass", "detail": f"{len(sql)} chars, clean"})

    # Reject raw user-supplied parameter placeholders before parsing
    if f":{TENANT_PARAM_NAME}" in sql or f"${TENANT_PARAM_NAME}" in sql:
        return ValidationResult(
            passed=False,
            errors=["Query attempted to reference internal tenant parameter directly."],
            policy_checks=[{"check": "parameter_smuggling", "status": "fail", "detail": "Reserved param"}],
        )

    # 1. Strict single-statement AST parsing (fail closed)
    try:
        parsed = sqlglot.parse(sql, read=read_dialect)
    except (ParseError, Exception) as exc:
        return ValidationResult(
            passed=False,
            errors=[f"SQL failed AST parsing (fail closed): {exc}"],
            policy_checks=[{"check": "ast_parse", "status": "fail", "detail": str(exc)[:180]}],
        )

    non_empty_stmts = [stmt for stmt in parsed if stmt is not None]
    if len(non_empty_stmts) != 1:
        return ValidationResult(
            passed=False,
            errors=[
                f"Exactly one SQL statement is allowed; received {len(non_empty_stmts)} statements."
            ],
            policy_checks=[
                {"check": "single_statement", "status": "fail", "detail": f"count={len(non_empty_stmts)}"}
            ],
        )

    ast = non_empty_stmts[0]
    checks.append({"check": "single_statement", "status": "pass", "detail": "1 statement parsed"})

    # 2. Root statement allowlist
    if not isinstance(ast, _ALLOWED_ROOT_TYPES):
        return ValidationResult(
            passed=False,
            errors=[
                f"Statement type '{type(ast).__name__}' is forbidden. "
                "Only read-only SELECT, WITH, UNION, INTERSECT, or EXCEPT queries are permitted."
            ],
            policy_checks=[
                {"check": "statement_allowlist", "status": "fail", "detail": type(ast).__name__}
            ],
        )
    checks.append({"check": "statement_allowlist", "status": "pass", "detail": type(ast).__name__})

    # 3. Walk EVERY AST node: forbid DDL/DML/admin, locks, non-allowlisted functions, raw placeholders
    cte_count = 0
    for node in ast.walk():
        if getattr(node, "comments", None):
            errors.append("Embedded SQL comments are disallowed by security policy.")
            continue

        if isinstance(node, _FORBIDDEN_NODE_TYPES):
            errors.append(f"Forbidden SQL construct detected: {type(node).__name__}.")
            continue

        if isinstance(node, exp.Placeholder):
            errors.append("Raw SQL parameter placeholders are not permitted.")
            continue

        if isinstance(node, exp.Offset):
            off_expr = node.expression
            if isinstance(off_expr, exp.Literal) and off_expr.is_number:
                try:
                    off_val = int(off_expr.this)
                except ValueError:
                    errors.append(f"OFFSET must be a non-negative integer <= {MAX_OFFSET}.")
                else:
                    if off_val < 0 or off_val > MAX_OFFSET:
                        errors.append(f"OFFSET exceeds maximum allowed value ({MAX_OFFSET}).")
            else:
                errors.append(f"OFFSET must be a non-negative integer literal <= {MAX_OFFSET}.")
            continue

        if isinstance(node, exp.With) and node.args.get("recursive"):
            errors.append("RECURSIVE CTEs are blocked to prevent denial-of-service recursion.")

        if isinstance(node, exp.CTE):
            cte_count += 1
            if not isinstance(node.this, _ALLOWED_ROOT_TYPES):
                errors.append(
                    f"CTE '{node.alias}' must be read-only SELECT; found {type(node.this).__name__}."
                )

        if isinstance(node, exp.Select) and node.args.get("locks"):
            errors.append("Row-locking clauses (FOR UPDATE / FOR SHARE) are forbidden.")

        if isinstance(node, exp.Join):
            side = (node.side or "").upper()
            kind = (node.kind or "").upper()
            has_on = node.args.get("on") is not None
            has_using = node.args.get("using") is not None
            if side == "CROSS" or kind == "CROSS" or (not has_on and not has_using and kind != "NATURAL"):
                errors.append("CROSS JOIN and implicit Cartesian joins without ON/USING are forbidden.")

        fn_err = _validate_function_node(node)
        if fn_err:
            errors.append(fn_err)

    if cte_count > _MAX_CTES:
        errors.append(f"Too many CTEs ({cte_count} > max {_MAX_CTES}).")

    depth = _subquery_depth(ast)
    if depth > _MAX_SUBQUERY_DEPTH:
        errors.append(f"Subquery nesting depth ({depth}) exceeds maximum ({_MAX_SUBQUERY_DEPTH}).")

    if errors:
        checks.append({"check": "deterministic_policy", "status": "fail", "detail": errors[0]})
        return ValidationResult(
            passed=False,
            sanitized_sql=ast.sql(dialect=read_dialect),
            errors=errors,
            policy_checks=checks,
        )
    checks.append({"check": "deterministic_policy", "status": "pass", "detail": "No forbidden nodes/functions"})

    # 4. Resolve scopes (CTEs, subqueries, aliases) using sqlglot.optimizer.scope
    try:
        scopes = traverse_scope(ast)
    except (OptimizeError, Exception) as exc:
        return ValidationResult(
            passed=False,
            errors=[f"Failed to resolve SQL query scope (fail closed): {exc}"],
            policy_checks=[*checks, {"check": "scope_resolution", "status": "fail", "detail": str(exc)[:180]}],
        )

    if not scopes:
        return ValidationResult(
            passed=False,
            errors=["Unable to resolve any valid query scope."],
            policy_checks=[*checks, {"check": "scope_resolution", "status": "fail", "detail": "empty scope"}],
        )

    tables_used_set: set[str] = set()
    columns_used_set: set[str] = set()
    cte_names: set[str] = {(c.alias or "").lower() for c in ast.find_all(exp.CTE) if c.alias}
    injected_scopes = 0

    # Pass 1: validate catalogs/schemas/tables and capture original case + quoting for every scope
    scope_table_maps: dict[int, dict[str, str]] = {}
    scope_alias_entries: dict[int, list[tuple[str, str, bool]]] = {}
    for scope in scopes:
        table_lookup: dict[str, str] = {}
        alias_entries: list[tuple[str, str, bool]] = []
        for source_name, source in scope.sources.items():
            if not isinstance(source, exp.Table):
                continue
            raw_table = (source.name or "").lower()
            raw_schema = (source.db or "").lower()
            raw_catalog = (source.catalog or "").lower()

            if raw_catalog:
                errors.append(f"Cross-catalog reference '{raw_catalog}.{raw_table}' is forbidden.")
                continue
            if raw_schema in BLOCKED_SCHEMAS or raw_schema not in ALLOWED_SCHEMAS:
                errors.append(f"Access to schema '{raw_schema}' is forbidden.")
                continue
            if raw_table in BLOCKED_TABLES:
                errors.append(f"Access to system catalog table '{raw_table}' is forbidden.")
                continue
            if raw_table in cte_names and source_name.lower() in scope.cte_sources:
                continue
            if raw_table not in schema_map:
                errors.append(f"Table '{raw_table}' does not exist in authorized schema.")
                continue
            if not policy.is_table_allowed(raw_table):
                errors.append(
                    f"RBAC denied: role '{policy.name}' cannot access table '{raw_table}'."
                )
                continue

            tables_used_set.add(raw_table)
            alias_key = source_name.lower()
            table_lookup[alias_key] = raw_table
            display_alias, alias_quoted = _extract_table_alias_info(source, source_name)
            alias_entries.append((display_alias, raw_table, alias_quoted))

        scope_table_maps[id(scope)] = table_lookup
        scope_alias_entries[id(scope)] = alias_entries

    if not errors:
        # Pass 2: enforce SELECT *, scope.columns, extra clauses (HAVING/ORDER/GROUP/WHERE/QUALIFY/FILTER/WINDOW),
        # JOIN USING RBAC, JOIN ON cross-table equality, and tenant isolation rewrites.
        for scope in scopes:
            table_lookup = scope_table_maps[id(scope)]
            alias_entries = scope_alias_entries[id(scope)]
            scope_physical_tables = list(dict.fromkeys(table_lookup.values()))

            # Enforce SELECT * / t.* against denied columns
            star_errors = _check_select_star_on_denied_cols(scope, table_lookup, policy)
            errors.extend(star_errors)

            # Enforce every column reference reported by sqlglot scope.columns
            for col in scope.columns:
                _validate_column_ref(
                    col,
                    scope=scope,
                    scope_table_maps=scope_table_maps,
                    schema_map=schema_map,
                    policy=policy,
                    columns_used_set=columns_used_set,
                    errors=errors,
                )

            # C-1: Walk clauses where SQLGlot v30 scope.columns omits unqualified columns
            for clause_node in _iter_scope_nodes(scope.expression, _EXTRA_CLAUSE_TYPES):
                clause_name = type(clause_node).__name__.upper()
                for col in _iter_scope_columns(clause_node):
                    _validate_column_ref(
                        col,
                        scope=scope,
                        scope_table_maps=scope_table_maps,
                        schema_map=schema_map,
                        policy=policy,
                        columns_used_set=columns_used_set,
                        errors=errors,
                        context_label=clause_name,
                    )

            # C-1 & M-2: Validate JOIN USING RBAC and JOIN ON cross-table equality in this scope
            for join_node in _iter_scope_nodes(scope.expression, (exp.Join,)):
                kind = (join_node.kind or "").upper()
                using_arg = join_node.args.get("using")
                on_arg = join_node.args.get("on")
                if using_arg is not None:
                    using_items = using_arg if isinstance(using_arg, list) else [using_arg]
                    for u_item in using_items:
                        u_col = (u_item.name or "").lower()
                        if not u_col:
                            continue
                        if u_col == TENANT_PARAM_NAME:
                            errors.append("Forbidden reference to internal tenant parameter.")
                            continue
                        for tbl in scope_physical_tables:
                            denied = policy.denied_columns_for(tbl)
                            if u_col in denied:
                                errors.append(
                                    f"RBAC denied: role '{policy.name}' cannot access restricted column "
                                    f"'{tbl}.{u_col}' (JOIN USING)."
                                )
                            elif u_col in schema_map.get(tbl, frozenset()):
                                columns_used_set.add(f"{tbl}.{u_col}")
                elif on_arg is not None:
                    if not _has_cross_table_eq(on_arg, table_lookup, schema_map):
                        errors.append(
                            "Cartesian or tautological JOIN ON condition is forbidden; "
                            "JOIN ON must equate columns from distinct tables/aliases."
                        )
                elif kind == "NATURAL" and len(scope_physical_tables) >= 2:
                    shared_cols: set[str] = set()
                    for i, t1 in enumerate(scope_physical_tables):
                        c1 = schema_map.get(t1, frozenset())
                        for t2 in scope_physical_tables[i + 1 :]:
                            shared_cols.update(c1 & schema_map.get(t2, frozenset()))
                    for t in scope_physical_tables:
                        for sc in shared_cols & policy.denied_columns_for(t):
                            errors.append(
                                f"RBAC denied: role '{policy.name}' cannot access restricted column "
                                f"'{t}.{sc}' (NATURAL JOIN)."
                            )

            # 5. Tenant isolation AST rewrite on EVERY physical table scope!
            if inject_tenant and isinstance(scope.expression, exp.Select):
                for display_alias, real_table, alias_quoted in alias_entries:
                    if real_table in tenant_tables:
                        _inject_tenant_predicate(
                            scope.expression,
                            display_alias,
                            alias_quoted=alias_quoted,
                        )
                        injected_scopes += 1

    # Double-check all raw Table nodes in case optimizer skipped an edge node
    for tbl in ast.find_all(exp.Table):
        tname = (tbl.name or "").lower()
        tdb = (tbl.db or "").lower()
        if tdb in BLOCKED_SCHEMAS or tname in BLOCKED_TABLES:
            err = f"Access to system catalog '{tdb + '.' if tdb else ''}{tname}' is forbidden."
            if err not in errors:
                errors.append(err)

    if errors:
        checks.append({"check": "rbac_and_catalog", "status": "fail", "detail": errors[0]})
        return ValidationResult(
            passed=False,
            sanitized_sql=ast.sql(dialect=read_dialect),
            tables_used=sorted(tables_used_set),
            columns_used=sorted(columns_used_set),
            errors=list(dict.fromkeys(errors)),
            policy_checks=checks,
        )

    checks.append(
        {
            "check": "rbac_and_catalog",
            "status": "pass",
            "detail": f"role={policy.name}, tables={len(tables_used_set)}",
        }
    )

    # 6. Outer LIMIT clamp
    sanitized_no_tenant = sqlglot.parse_one(sql, read=read_dialect).sql(dialect=read_dialect)
    ast, limit_applied = _clamp_outer_limit(ast, max_rows)
    rewritten_sql = ast.sql(dialect=read_dialect)
    checks.append(
        {
            "check": "tenant_isolation",
            "status": "pass",
            "detail": f"Injected tenant predicate into {injected_scopes} table scope(s)",
        }
    )
    checks.append(
        {
            "check": "limit_clamp",
            "status": "pass",
            "detail": f"LIMIT <= {limit_applied}",
        }
    )

    cost = estimate_query_cost(
        ast,
        tables_used=sorted(tables_used_set),
        subquery_depth=depth,
        cte_count=cte_count,
        high_cost_threshold=high_cost_threshold,
    )
    checks.append(
        {
            "check": "cost_estimate",
            "status": "warn" if cost.requires_confirmation else "pass",
            "detail": f"score={cost.score} ({cost.level})",
        }
    )

    if cost.requires_confirmation:
        warnings.append("Query cost exceeds confirmation threshold.")

    return ValidationResult(
        passed=True,
        sanitized_sql=sanitized_no_tenant,
        rewritten_sql=rewritten_sql,
        tables_used=sorted(tables_used_set),
        columns_used=sorted(columns_used_set),
        warnings=warnings,
        ast_summary={
            "statement_type": type(ast).__name__,
            "tables": sorted(tables_used_set),
            "cte_count": cte_count,
            "subquery_depth": depth,
            "join_count": sum(1 for _ in ast.find_all(exp.Join)),
            "has_aggregation": bool(list(ast.find_all(exp.AggFunc)) or list(ast.find_all(exp.Group))),
            "has_window": bool(list(ast.find_all(exp.Window))),
            "tenant_scopes_rewritten": injected_scopes,
            "limit_applied": limit_applied,
        },
        policy_checks=checks,
        cost=cost,
        tenant_injected_scopes=injected_scopes,
        limit_applied=limit_applied,
    )
