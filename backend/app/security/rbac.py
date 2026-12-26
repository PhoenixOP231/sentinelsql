from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RoleName = Literal["admin", "analyst", "viewer"]
AuditScope = Literal["tenant", "own"]

ALL_TABLES: frozenset[str] = frozenset(
    {
        "departments",
        "employees",
        "customers",
        "products",
        "inventory",
        "orders",
        "order_items",
        "sales",
        "payments",
    }
)

VIEWER_TABLES: frozenset[str] = frozenset(
    {
        "departments",
        "products",
        "inventory",
        "orders",
        "order_items",
        "sales",
    }
)

ANALYST_DENIED_COLUMNS: dict[str, frozenset[str]] = {
    "employees": frozenset({"salary"}),
    "customers": frozenset({"email", "phone"}),
    "payments": frozenset({"card_last4"}),
}


@dataclass(frozen=True, slots=True)
class RolePolicy:
    name: RoleName
    allowed_tables: frozenset[str]
    denied_columns: dict[str, frozenset[str]]
    can_export: bool
    can_manage_connections: bool
    audit_scope: AuditScope

    def is_table_allowed(self, table: str) -> bool:
        return table.lower() in self.allowed_tables

    def denied_columns_for(self, table: str) -> frozenset[str]:
        return self.denied_columns.get(table.lower(), frozenset())

    def is_column_allowed(self, table: str, column: str) -> bool:
        t = table.lower()
        c = column.lower()
        if t not in self.allowed_tables:
            return False
        return c not in self.denied_columns.get(t, frozenset())

    def to_permissions_dict(self) -> dict[str, object]:
        return {
            "allowed_tables": sorted(self.allowed_tables),
            "denied_columns": {k: sorted(v) for k, v in sorted(self.denied_columns.items())},
            "can_export": self.can_export,
            "can_manage_connections": self.can_manage_connections,
            "audit_scope": self.audit_scope,
        }


ROLE_POLICIES: dict[RoleName, RolePolicy] = {
    "admin": RolePolicy(
        name="admin",
        allowed_tables=ALL_TABLES,
        denied_columns={},
        can_export=True,
        can_manage_connections=True,
        audit_scope="tenant",
    ),
    "analyst": RolePolicy(
        name="analyst",
        allowed_tables=ALL_TABLES,
        denied_columns=ANALYST_DENIED_COLUMNS,
        can_export=True,
        can_manage_connections=False,
        audit_scope="own",
    ),
    "viewer": RolePolicy(
        name="viewer",
        allowed_tables=VIEWER_TABLES,
        denied_columns={},
        can_export=False,
        can_manage_connections=False,
        audit_scope="own",
    ),
}

TENANT_IDS: frozenset[str] = frozenset({"acme_global", "nordic_retail"})


def get_role_policy(role: str) -> RolePolicy:
    """Resolve role policy strictly; raise ValueError for unknown roles."""
    policy = ROLE_POLICIES.get(role.lower())  # type: ignore[arg-type]
    if policy is None:
        raise ValueError(f"Unknown RBAC role: {role!r}")
    return policy
