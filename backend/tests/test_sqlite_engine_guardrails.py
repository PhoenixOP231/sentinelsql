from __future__ import annotations

from pathlib import Path

import pytest

from app.db.adapters import DatabaseExecutionError, SQLiteReadOnlyAdapter


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO departments (name, region, budget) VALUES ('Evil', 'APAC', 1)",
        "UPDATE orders SET total_amount = 0",
        "DELETE FROM orders",
        "DROP TABLE orders",
        "CREATE TABLE hacked (id INT)",
        "ATTACH DATABASE ':memory:' AS extra",
        "PRAGMA table_info(orders)",
        "SELECT name FROM sqlite_master",
        "SELECT name FROM sqlite_schema",
        "SELECT * FROM sqlite_stat2",
        "SELECT * FROM sqlite_stat3",
        "SELECT load_extension('evil')",
        "SELECT randomblob(10000)",
        "SELECT printf('%.*c', 100000000, 'a') FROM products",
        "SELECT sqlite_version()",
    ],
)
async def test_sqlite_engine_independently_blocks_unsafe_sql(
    test_db_paths: tuple[Path, Path],
    sql: str,
) -> None:
    """Even if the AST validator were bypassed, SQLite mode=ro + set_authorizer MUST block these."""
    _, demo_path = test_db_paths
    adapter = SQLiteReadOnlyAdapter(demo_path)
    with pytest.raises(DatabaseExecutionError):
        await adapter.execute_readonly(sql, tenant_id="acme_global", max_rows=10, timeout_seconds=2.0)


async def test_sqlite_engine_allows_safe_select(test_db_paths: tuple[Path, Path]) -> None:
    _, demo_path = test_db_paths
    adapter = SQLiteReadOnlyAdapter(demo_path)
    res = await adapter.execute_readonly(
        "SELECT name FROM departments WHERE tenant_id = :__sentinel_tenant_id LIMIT 5",
        tenant_id="acme_global",
        max_rows=5,
    )
    assert res.row_count == 5
    assert res.columns == ["name"]
    assert res.explain_plan == []  # redundant EXPLAIN removed from execute path


async def test_sqlite_operational_error_is_sanitized(test_db_paths: tuple[Path, Path]) -> None:
    _, demo_path = test_db_paths
    adapter = SQLiteReadOnlyAdapter(demo_path)
    with pytest.raises(DatabaseExecutionError) as exc_info:
        await adapter.execute_readonly(
            "SELECT nonexistent_secret_col FROM departments LIMIT 1",
            tenant_id="acme_global",
            max_rows=1,
        )
    assert "nonexistent_secret_col" not in str(exc_info.value)
