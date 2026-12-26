from __future__ import annotations

from pathlib import Path

import pytest

from app.db.adapters import SQLiteReadOnlyAdapter
from app.security.rbac import get_role_policy
from app.security.sql_validator import validate_and_rewrite_sql

ADMIN = get_role_policy("admin")
ANALYST = get_role_policy("analyst")
VIEWER = get_role_policy("viewer")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT name, budget FROM departments ORDER BY budget DESC LIMIT 5",
        "WITH top_sales AS (SELECT product_id, SUM(revenue) AS rev FROM sales GROUP BY product_id) "
        "SELECT p.name, t.rev FROM top_sales t JOIN products p ON t.product_id = p.id LIMIT 10",
        "SELECT region, SUM(revenue) AS rev FROM sales GROUP BY region "
        "UNION SELECT region, SUM(total_amount) AS rev FROM orders GROUP BY region",
        "SELECT region FROM sales INTERSECT SELECT region FROM orders",
        "SELECT region FROM departments EXCEPT SELECT region FROM sales",
        "SELECT STRFTIME('%Y-%m', sale_date) AS m, SUM(revenue) AS rev FROM sales GROUP BY m",
        "SELECT product_id, SUM(revenue) AS rev, LAG(SUM(revenue)) OVER (ORDER BY product_id) AS prev FROM sales GROUP BY product_id",
        "SELECT IFNULL(card_last4, 'NONE') FROM payments LIMIT 5",
        "SELECT JULIANDAY(order_date) FROM orders LIMIT 5",
        "SELECT * FROM orders LIMIT 5",  # viewer & admin have no denied cols on orders
    ],
)
def test_valid_readonly_queries_pass(sql: str) -> None:
    res = validate_and_rewrite_sql(sql, policy=ADMIN, max_rows=500)
    assert res.passed, f"Expected pass, got errors: {res.errors}"
    assert res.rewritten_sql is not None
    assert ":__sentinel_tenant_id" in res.rewritten_sql
    assert res.tenant_injected_scopes >= 1
    assert res.limit_applied is not None and res.limit_applied <= 500


@pytest.mark.parametrize(
    "bad_sql",
    [
        "",
        "   ",
        "SELECT 1; DROP TABLE orders",
        "INSERT INTO departments (name, region, budget) VALUES ('x', 'y', 1)",
        "UPDATE orders SET total_amount = 0",
        "DELETE FROM orders",
        "DROP TABLE sales",
        "ALTER TABLE orders ADD COLUMN evil TEXT",
        "CREATE TABLE evil (id INT)",
        "TRUNCATE TABLE orders",
        "GRANT ALL ON orders TO public",
        "REVOKE SELECT ON orders FROM public",
        "PRAGMA table_info(orders)",
        "ATTACH DATABASE '/tmp/evil.db' AS evil",
        "VACUUM",
        "REINDEX",
        "EXPLAIN SELECT * FROM orders",
        "CALL evil_proc()",
        "PREPARE stmt AS SELECT * FROM orders",
        "WITH d AS (DELETE FROM orders RETURNING *) SELECT * FROM d",
        "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 50) SELECT n FROM r",
        "SELECT * INTO backup_orders FROM orders",
        "SELECT id FROM orders FOR UPDATE",
        "SELECT id FROM orders FOR SHARE",
        "SELECT PG_SLEEP(5)",
        "SELECT SLEEP(5)",
        "SELECT BENCHMARK(1000000, 1)",
        "SELECT LOAD_EXTENSION('evil.so')",
        "SELECT PG_READ_FILE('/etc/passwd')",
        "SELECT RANDOMBLOB(1000000)",
        "SELECT ZEROBLOB(1000000)",
        "SELECT SQLITE_VERSION()",
        "SELECT DBLINK('host=evil', 'SELECT 1')",
        "SELECT name FROM sqlite_master",
        "SELECT name FROM sqlite_schema",
        "SELECT table_name FROM information_schema.tables",
        "SELECT tablename FROM pg_catalog.pg_tables",
        "SELECT * FROM orders o CROSS JOIN products p",
        "SELECT * FROM orders, products",
        "SELECT * FROM orders -- comment bypass",
        "SELECT /* comment */ id FROM orders",
        "SELECT id FROM orders\x00",
        "SELECT * FROM ((((INVALID SQL SYNTAX",
        "SELECT id FROM orders WHERE tenant_id = :__sentinel_tenant_id",
        "SELECT id FROM orders WHERE id = :user_param",
        "SELECT id FROM other_schema.orders",
    ],
)
def test_adversarial_sql_is_blocked(bad_sql: str) -> None:
    res = validate_and_rewrite_sql(bad_sql, policy=ADMIN)
    assert not res.passed, f"Expected block for: {bad_sql!r}, but got rewritten={res.rewritten_sql}"
    assert len(res.errors) >= 1


def test_query_length_limit_enforced() -> None:
    huge = "SELECT id FROM orders WHERE region = '" + ("A" * 10500) + "'"
    res = validate_and_rewrite_sql(huge, policy=ADMIN, max_query_length=10000)
    assert not res.passed


def test_rbac_viewer_table_blocks() -> None:
    for tbl in ("employees", "customers", "payments"):
        res = validate_and_rewrite_sql(f"SELECT id FROM {tbl} LIMIT 5", policy=VIEWER)
        assert not res.passed, f"Viewer should be blocked from {tbl}"
        assert "rbac denied" in " ".join(res.errors).lower()

    # Viewer can query allowed tables
    ok = validate_and_rewrite_sql("SELECT name, category FROM products LIMIT 5", policy=VIEWER)
    assert ok.passed


def test_rbac_analyst_column_blocks_including_side_channels_and_select_star() -> None:
    blocked_queries = [
        "SELECT full_name, salary FROM employees LIMIT 5",
        "SELECT * FROM employees LIMIT 5",
        "SELECT e.* FROM employees e LIMIT 5",
        "SELECT full_name FROM employees WHERE salary > 120000",
        "SELECT d.name FROM departments d JOIN employees e ON d.id = e.department_id ORDER BY e.salary DESC",
        "SELECT id FROM orders o WHERE EXISTS (SELECT 1 FROM employees e WHERE e.id = o.employee_id AND e.salary > 100000)",
        "WITH cte AS (SELECT * FROM employees) SELECT full_name FROM cte",
        "SELECT company_name, email FROM customers LIMIT 5",
        "SELECT phone FROM customers LIMIT 5",
        "SELECT * FROM customers LIMIT 5",
        "SELECT id, card_last4 FROM payments LIMIT 5",
        "SELECT * FROM payments LIMIT 5",
        "SELECT id FROM payments WHERE card_last4 = '1234'",
        "SELECT full_name FROM employees ORDER BY (SELECT salary FROM employees LIMIT 1)",
    ]
    for q in blocked_queries:
        res = validate_and_rewrite_sql(q, policy=ANALYST)
        assert not res.passed, f"Analyst should be blocked for: {q}"

    # Permitted columns on sensitive tables DO pass for analyst!
    allowed = validate_and_rewrite_sql(
        "SELECT full_name, title, region FROM employees LIMIT 10", policy=ANALYST
    )
    assert allowed.passed, f"Unexpected errors: {allowed.errors}"


def test_limit_clamping() -> None:
    res = validate_and_rewrite_sql("SELECT id FROM orders LIMIT 99999", policy=ADMIN, max_rows=250)
    assert res.passed
    assert res.limit_applied == 250
    assert "LIMIT 250" in (res.rewritten_sql or "")

    res_low = validate_and_rewrite_sql("SELECT id FROM orders LIMIT 7", policy=ADMIN, max_rows=250)
    assert res_low.passed
    assert res_low.limit_applied == 7

    res_missing = validate_and_rewrite_sql("SELECT id FROM orders", policy=ADMIN, max_rows=100)
    assert res_missing.passed
    assert res_missing.limit_applied == 100


async def test_or_1_eq_1_tenant_bypass_defeated_on_real_sqlite(test_db_paths: tuple[Path, Path]) -> None:
    _, demo_path = test_db_paths
    adapter = SQLiteReadOnlyAdapter(demo_path)

    attack_sql = "SELECT DISTINCT tenant_id FROM orders WHERE region = 'Mars' OR 1 = 1"
    val = validate_and_rewrite_sql(attack_sql, policy=ADMIN, dialect="sqlite")
    assert val.passed
    assert val.rewritten_sql is not None

    # Execute as acme_global: MUST NEVER return nordic_retail!
    acme_res = await adapter.execute_readonly(val.rewritten_sql, tenant_id="acme_global", max_rows=50)
    tenants_seen = {row[0] for row in acme_res.rows}
    assert tenants_seen == {"acme_global"}

    # Execute as nordic_retail: MUST NEVER return acme_global!
    nordic_res = await adapter.execute_readonly(val.rewritten_sql, tenant_id="nordic_retail", max_rows=50)
    assert {row[0] for row in nordic_res.rows} == {"nordic_retail"}


def test_cost_estimator_flags_heavy_unfiltered_multijoin() -> None:
    heavy_sql = (
        "SELECT o.id, p.name, d.name, s.revenue, c.company_name "
        "FROM orders o "
        "JOIN order_items oi ON o.id = oi.order_id "
        "JOIN products p ON oi.product_id = p.id "
        "JOIN sales s ON o.id = s.order_id "
        "JOIN departments d ON s.department_id = d.id "
        "JOIN customers c ON o.customer_id = c.id "
        "WHERE c.company_name LIKE '%tech%' "
        "GROUP BY o.id, p.name, d.name, s.revenue, c.company_name "
        "ORDER BY s.revenue DESC"
    )
    res = validate_and_rewrite_sql(heavy_sql, policy=ADMIN, high_cost_threshold=60)
    assert res.passed
    assert res.cost is not None
    assert res.cost.score >= 60
    assert res.cost.requires_confirmation is True


@pytest.mark.parametrize(
    "bypass_sql",
    [
        "SELECT method FROM payments GROUP BY method HAVING COUNT(card_last4) > 0",
        "SELECT department_id FROM employees GROUP BY department_id HAVING AVG(salary) > 50000",
        "SELECT segment FROM customers GROUP BY segment HAVING LENGTH(MIN(email)) > 5",
        "SELECT segment FROM customers GROUP BY segment HAVING SUBSTR(MAX(phone), 1, 1) = '5'",
        "SELECT department_id FROM employees GROUP BY department_id HAVING salary > 100000",
        "SELECT id FROM orders o WHERE EXISTS (SELECT 1 FROM employees e WHERE e.id = o.employee_id GROUP BY e.department_id HAVING AVG(salary) > 0)",
        "WITH c AS (SELECT id FROM departments) SELECT segment FROM customers GROUP BY segment HAVING MAX(email) IS NOT NULL",
        "SELECT e1.id FROM employees e1 JOIN employees e2 USING (salary)",
        "SELECT department_id, COUNT(id) FILTER (WHERE salary > 50000) FROM employees GROUP BY department_id",
        "SELECT full_name, ROW_NUMBER() OVER (ORDER BY salary DESC) AS rn FROM employees",
        "SELECT full_name FROM employees QUALIFY ROW_NUMBER() OVER (ORDER BY salary DESC) = 1",
        "SELECT e.full_name FROM employees e WHERE EXISTS (SELECT 1 FROM departments d WHERE d.id = e.department_id GROUP BY d.id HAVING MAX(salary) > 0)",
        "SELECT e.full_name FROM employees e WHERE EXISTS (SELECT 1 FROM departments d GROUP BY d.id HAVING MAX(e.salary) > 0)",
    ],
)
def test_c1_rbac_having_using_and_clause_bypasses_blocked(bypass_sql: str) -> None:
    res = validate_and_rewrite_sql(bypass_sql, policy=ANALYST)
    assert not res.passed, f"Analyst MUST be blocked for: {bypass_sql}"
    assert "rbac denied" in " ".join(res.errors).lower()


def test_c1_using_on_permitted_column_allowed() -> None:
    res = validate_and_rewrite_sql(
        "SELECT e1.full_name FROM employees e1 JOIN employees e2 USING (department_id) LIMIT 5",
        policy=ANALYST,
    )
    assert res.passed, f"Expected permitted USING join to pass, got: {res.errors}"


@pytest.mark.parametrize("dialect", ["sqlite", "postgres", "mysql"])
def test_h3_tenant_placeholder_preserved_across_dialects(dialect: str) -> None:
    res = validate_and_rewrite_sql(
        "SELECT id, total_amount FROM orders WHERE region = 'Europe' LIMIT 5",
        policy=ADMIN,
        dialect=dialect,
    )
    assert res.passed, f"{dialect} failed: {res.errors}"
    assert res.rewritten_sql is not None
    assert ":__sentinel_tenant_id" in res.rewritten_sql
    assert "%(__sentinel_tenant_id)s" not in res.rewritten_sql


def test_h3_postgres_preserves_mixed_case_quoted_alias() -> None:
    res = validate_and_rewrite_sql(
        'SELECT "OrderRec".id FROM orders AS "OrderRec" LIMIT 5',
        policy=ADMIN,
        dialect="postgres",
    )
    assert res.passed, f"Unexpected errors: {res.errors}"
    assert '"OrderRec".tenant_id = :__sentinel_tenant_id' in (res.rewritten_sql or "")


def test_m1_printf_blocked_in_ast_validator() -> None:
    res = validate_and_rewrite_sql(
        "SELECT printf('%.*c', 100000000, 'a') FROM products LIMIT 1",
        policy=ADMIN,
    )
    assert not res.passed
    assert "printf" in " ".join(res.errors).lower()


@pytest.mark.parametrize(
    "cartesian_sql",
    [
        "SELECT o.id, s.id FROM orders o JOIN sales s ON 1 = 1",
        "SELECT o.id, s.id FROM orders o JOIN sales s ON 'a' = 'a'",
        "SELECT o.id, s.id FROM orders o JOIN sales s ON o.id = o.id",
        "SELECT o.id, s.id FROM orders o JOIN sales s ON 1 = 1 OR o.id = s.order_id",
    ],
)
def test_m2_tautological_cartesian_join_on_blocked(cartesian_sql: str) -> None:
    res = validate_and_rewrite_sql(cartesian_sql, policy=ADMIN)
    assert not res.passed, f"Expected block for Cartesian join: {cartesian_sql}"
    assert any("cartesian" in e.lower() or "distinct tables" in e.lower() for e in res.errors)


def test_m2_real_fk_join_passes() -> None:
    res = validate_and_rewrite_sql(
        "SELECT o.id, s.revenue FROM orders o JOIN sales s ON o.id = s.order_id AND s.region = 'Europe' LIMIT 5",
        policy=ADMIN,
    )
    assert res.passed, f"Expected real FK join to pass, got: {res.errors}"


def test_m3_mysql_hash_comments_blocked_but_literal_hash_allowed() -> None:
    blocked = validate_and_rewrite_sql("SELECT id FROM orders # bypass", policy=ADMIN, dialect="mysql")
    assert not blocked.passed
    assert "comment" in " ".join(blocked.errors).lower()

    allowed = validate_and_rewrite_sql(
        "SELECT id FROM orders WHERE region = 'Order #1' LIMIT 5", policy=ADMIN, dialect="mysql"
    )
    assert allowed.passed, f"String literal '#' should be allowed: {allowed.errors}"


@pytest.mark.parametrize(
    "bad_offset_sql",
    [
        "SELECT id FROM orders LIMIT 10 OFFSET 10001",
        "SELECT id FROM orders LIMIT 10 OFFSET 999999",
        "SELECT id FROM orders LIMIT 10 OFFSET -1",
        "SELECT id FROM orders LIMIT 10 OFFSET (SELECT 1)",
    ],
)
def test_l1_max_offset_enforced(bad_offset_sql: str) -> None:
    res = validate_and_rewrite_sql(bad_offset_sql, policy=ADMIN)
    assert not res.passed
    assert "offset" in " ".join(res.errors).lower()


def test_l1_offset_within_bounds_allowed() -> None:
    res = validate_and_rewrite_sql("SELECT id FROM orders LIMIT 10 OFFSET 10000", policy=ADMIN)
    assert res.passed, f"Unexpected errors: {res.errors}"


@pytest.mark.parametrize("tbl", ["sqlite_stat2", "sqlite_stat3"])
def test_l5_sqlite_stat_tables_blocked(tbl: str) -> None:
    res = validate_and_rewrite_sql(f"SELECT * FROM {tbl}", policy=ADMIN)
    assert not res.passed
