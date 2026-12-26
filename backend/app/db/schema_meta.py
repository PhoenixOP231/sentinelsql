from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.security.rbac import RolePolicy


@dataclass(frozen=True, slots=True)
class ColumnMeta:
    name: str
    data_type: str
    description: str
    primary_key: bool = False
    nullable: bool = False
    is_pii: bool = False
    fk_target: str | None = None  # e.g. "departments.id"


@dataclass(frozen=True, slots=True)
class TableMeta:
    name: str
    description: str
    columns: tuple[ColumnMeta, ...]
    has_tenant_id: bool = True
    estimated_large: bool = False

    @property
    def column_names(self) -> frozenset[str]:
        return frozenset(c.name for c in self.columns)


SCHEMA_VERSION = "2026.1"

DEMO_TABLES: tuple[TableMeta, ...] = (
    TableMeta(
        name="departments",
        description="Business departments and operating budgets.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("name", "TEXT", "Department name"),
            ColumnMeta("region", "TEXT", "Primary region"),
            ColumnMeta("budget", "REAL", "Annual budget in USD"),
        ),
    ),
    TableMeta(
        name="employees",
        description="Internal employees assigned to departments.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("department_id", "INTEGER", "Department FK", fk_target="departments.id"),
            ColumnMeta("full_name", "TEXT", "Employee full name"),
            ColumnMeta("title", "TEXT", "Job title"),
            ColumnMeta("region", "TEXT", "Assigned region"),
            ColumnMeta("salary", "REAL", "Annual base salary in USD", is_pii=True),
            ColumnMeta("hire_date", "TEXT", "ISO hire date"),
            ColumnMeta("status", "TEXT", "active or inactive"),
        ),
    ),
    TableMeta(
        name="customers",
        description="Enterprise customer accounts and contacts.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("company_name", "TEXT", "Customer company name"),
            ColumnMeta("contact_name", "TEXT", "Primary contact name"),
            ColumnMeta("email", "TEXT", "Contact email address", is_pii=True),
            ColumnMeta("phone", "TEXT", "Contact phone number", is_pii=True),
            ColumnMeta("segment", "TEXT", "Enterprise, Mid-Market, or SMB"),
            ColumnMeta("region", "TEXT", "Geographic region"),
            ColumnMeta("country", "TEXT", "Country name"),
            ColumnMeta("created_at", "TEXT", "Account creation date"),
        ),
        estimated_large=True,
    ),
    TableMeta(
        name="products",
        description="Product catalog with pricing and unit cost.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("sku", "TEXT", "Stock keeping unit"),
            ColumnMeta("name", "TEXT", "Product name"),
            ColumnMeta("category", "TEXT", "Product category"),
            ColumnMeta("unit_price", "REAL", "List unit price in USD"),
            ColumnMeta("unit_cost", "REAL", "Unit cost in USD"),
            ColumnMeta("is_active", "INTEGER", "1 if active else 0"),
        ),
    ),
    TableMeta(
        name="inventory",
        description="Warehouse inventory levels and reorder thresholds.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("product_id", "INTEGER", "Product FK", fk_target="products.id"),
            ColumnMeta("warehouse_region", "TEXT", "Warehouse region"),
            ColumnMeta("quantity_on_hand", "INTEGER", "Units currently in stock"),
            ColumnMeta("reorder_level", "INTEGER", "Reorder trigger threshold"),
            ColumnMeta("last_restocked_at", "TEXT", "ISO date of last restock"),
        ),
    ),
    TableMeta(
        name="orders",
        description="Customer sales orders across regions.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("customer_id", "INTEGER", "Customer FK", fk_target="customers.id"),
            ColumnMeta("employee_id", "INTEGER", "Sales rep FK", fk_target="employees.id"),
            ColumnMeta("order_date", "TEXT", "ISO order date"),
            ColumnMeta("status", "TEXT", "completed, processing, shipped, cancelled, or refunded"),
            ColumnMeta("region", "TEXT", "Order region"),
            ColumnMeta("currency", "TEXT", "ISO currency code"),
            ColumnMeta("discount_pct", "REAL", "Order discount percentage"),
            ColumnMeta("total_amount", "REAL", "Net order total in USD"),
        ),
        estimated_large=True,
    ),
    TableMeta(
        name="order_items",
        description="Line items within each customer order.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("order_id", "INTEGER", "Order FK", fk_target="orders.id"),
            ColumnMeta("product_id", "INTEGER", "Product FK", fk_target="products.id"),
            ColumnMeta("quantity", "INTEGER", "Units ordered"),
            ColumnMeta("unit_price", "REAL", "Unit sale price"),
            ColumnMeta("discount_amount", "REAL", "Discount in USD"),
            ColumnMeta("line_total", "REAL", "Net line total in USD"),
        ),
        estimated_large=True,
    ),
    TableMeta(
        name="sales",
        description="Denormalized revenue, cost, and profit ledger by sale date.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("order_id", "INTEGER", "Order FK", fk_target="orders.id"),
            ColumnMeta("product_id", "INTEGER", "Product FK", fk_target="products.id"),
            ColumnMeta("department_id", "INTEGER", "Department FK", fk_target="departments.id"),
            ColumnMeta("sale_date", "TEXT", "ISO sale date"),
            ColumnMeta("region", "TEXT", "Sale region"),
            ColumnMeta("channel", "TEXT", "Direct, Partner, or Online"),
            ColumnMeta("revenue", "REAL", "Recognized revenue in USD"),
            ColumnMeta("cost", "REAL", "Cost of goods sold in USD"),
            ColumnMeta("profit", "REAL", "Gross profit in USD"),
        ),
        estimated_large=True,
    ),
    TableMeta(
        name="payments",
        description="Payment transactions linked to customer orders.",
        columns=(
            ColumnMeta("id", "INTEGER", "Primary key", primary_key=True),
            ColumnMeta("tenant_id", "TEXT", "Tenant isolation key"),
            ColumnMeta("order_id", "INTEGER", "Order FK", fk_target="orders.id"),
            ColumnMeta("payment_date", "TEXT", "ISO payment date"),
            ColumnMeta("amount", "REAL", "Payment amount in USD"),
            ColumnMeta("method", "TEXT", "card, wire, ach, or invoice"),
            ColumnMeta("status", "TEXT", "paid, pending, failed, or refunded"),
            ColumnMeta("card_last4", "TEXT", "Last 4 card digits if card payment", nullable=True, is_pii=True),
        ),
        estimated_large=True,
    ),
)

DEMO_SCHEMA_MAP: dict[str, TableMeta] = {t.name: t for t in DEMO_TABLES}
TENANT_SCOPED_TABLES: frozenset[str] = frozenset(t.name for t in DEMO_TABLES if t.has_tenant_id)
LARGE_TABLES: frozenset[str] = frozenset(t.name for t in DEMO_TABLES if t.estimated_large)


def get_table_columns_map(schema_tables: dict[str, TableMeta] | None = None) -> dict[str, frozenset[str]]:
    source = schema_tables or DEMO_SCHEMA_MAP
    return {name: meta.column_names for name, meta in source.items()}


def get_authorized_schema(
    policy: RolePolicy,
    *,
    schema_tables: dict[str, TableMeta] | None = None,
    row_counts: dict[str, int] | None = None,
    strip_pii_meta: bool = False,
) -> dict[str, Any]:
    """Return role-filtered schema metadata and FK relationships."""
    source = schema_tables or DEMO_SCHEMA_MAP
    tables_out: list[dict[str, Any]] = []
    relationships: list[dict[str, str]] = []

    for table_name in sorted(source):
        if not policy.is_table_allowed(table_name):
            continue
        tmeta = source[table_name]
        denied_cols = policy.denied_columns_for(table_name)
        cols_out: list[dict[str, Any]] = []
        for col in tmeta.columns:
            if col.name.lower() in denied_cols:
                continue
            col_entry: dict[str, Any] = {
                "name": col.name,
                "type": col.data_type,
                "description": col.description,
                "primary_key": col.primary_key,
                "nullable": col.nullable,
                "is_pii": False if strip_pii_meta else col.is_pii,
            }
            if col.fk_target:
                target_table, target_col = col.fk_target.split(".", 1)
                if policy.is_table_allowed(target_table):
                    col_entry["fk_target"] = col.fk_target
                    relationships.append(
                        {
                            "from_table": table_name,
                            "from_column": col.name,
                            "to_table": target_table,
                            "to_column": target_col,
                        }
                    )
            cols_out.append(col_entry)

        tables_out.append(
            {
                "name": table_name,
                "description": tmeta.description,
                "row_count": (row_counts or {}).get(table_name, 0),
                "columns": cols_out,
                "denied_columns_hidden": [] if strip_pii_meta else sorted(denied_cols),
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "role": policy.name,
        "tables": tables_out,
        "relationships": relationships,
    }


_TABLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "departments": ("department", "dept", "budget", "team"),
    "employees": ("employee", "staff", "salary", "salaries", "hire", "rep", "sales rep", "headcount", "payroll"),
    "customers": ("customer", "client", "account", "company", "segment", "buyer", "email", "phone"),
    "products": ("product", "sku", "catalog", "item", "category", "price", "margin"),
    "inventory": ("inventory", "stock", "warehouse", "reorder", "restock", "on hand"),
    "orders": ("order", "purchase", "discount", "status", "refund", "cancel", "aov", "region"),
    "order_items": ("order item", "line item", "quantity", "units sold", "product revenue"),
    "sales": ("sale", "sales", "revenue", "profit", "cost", "growth", "monthly", "quarter", "channel", "trend", "yoy", "qoq"),
    "payments": ("payment", "paid", "pending", "failed", "invoice", "wire", "ach", "card", "billing"),
}


def select_relevant_schema_ddl(
    question: str,
    policy: RolePolicy,
    *,
    max_tables: int = 6,
) -> tuple[str, list[str]]:
    """Select minimal authorized tables relevant to the question to reduce LLM token usage."""
    q = question.lower()
    scores: list[tuple[int, str]] = []
    for table_name in sorted(DEMO_SCHEMA_MAP):
        if not policy.is_table_allowed(table_name):
            continue
        score = sum(2 if kw in q else 0 for kw in _TABLE_KEYWORDS.get(table_name, ()))
        if table_name in q:
            score += 3
        scores.append((score, table_name))

    scores.sort(key=lambda item: (-item[0], item[1]))
    chosen = [name for score, name in scores if score > 0][:max_tables]
    if not chosen:
        chosen = [t for t in ("sales", "orders", "products", "departments", "customers") if policy.is_table_allowed(t)][:max_tables]

    # Always include directly referenced FK parent tables if authorized
    expanded = list(chosen)
    for name in list(chosen):
        for col in DEMO_SCHEMA_MAP[name].columns:
            if col.fk_target:
                target_table = col.fk_target.split(".", 1)[0]
                if policy.is_table_allowed(target_table) and target_table not in expanded and len(expanded) < max_tables + 2:
                    expanded.append(target_table)

    lines: list[str] = []
    for name in expanded:
        tmeta = DEMO_SCHEMA_MAP[name]
        denied = policy.denied_columns_for(name)
        col_defs = [
            f"{c.name} {c.data_type}" + (f" -> {c.fk_target}" if c.fk_target and policy.is_table_allowed(c.fk_target.split('.')[0]) else "")
            for c in tmeta.columns
            if c.name.lower() not in denied and c.name != "tenant_id"
        ]
        lines.append(f"TABLE {name} ({', '.join(col_defs)})")

    return "\n".join(lines), expanded
