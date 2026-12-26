from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class DemoLoginRequest(BaseModel):
    role: Literal["admin", "analyst", "viewer"]
    tenant_id: Literal["acme_global", "nordic_retail"] = "acme_global"


class CreateConnectionRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    engine: Literal["postgresql", "mysql"]
    dsn: str = Field(min_length=10, max_length=1024)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=10000)
    connection_id: str | None = None
    provider: str | None = None
    confirm_high_cost: bool = False
    max_rows: int | None = Field(default=None, ge=1, le=1000)
    previous_sql: str | None = Field(default=None, max_length=10000)


_MAX_EXPORT_COLUMNS = 100
_MAX_EXPORT_CELL_BYTES = 32 * 1024


class ExportRequest(BaseModel):
    format: Literal["csv", "json"] = "csv"
    filename: str = Field(default="sentinelsql_export", max_length=80)
    columns: list[str] = Field(max_length=_MAX_EXPORT_COLUMNS)
    rows: list[list[Any]] = Field(max_length=5000)

    @field_validator("columns")
    @classmethod
    def validate_column_names(cls, cols: list[str]) -> list[str]:
        if len(cols) > _MAX_EXPORT_COLUMNS:
            raise ValueError(f"Export exceeds maximum column count ({_MAX_EXPORT_COLUMNS}).")
        for col in cols:
            if len(col.encode("utf-8")) > _MAX_EXPORT_CELL_BYTES:
                raise ValueError("Export column name exceeds maximum allowed size (32KB).")
        return cols

    @field_validator("rows")
    @classmethod
    def validate_row_cells(cls, rows: list[list[Any]]) -> list[list[Any]]:
        for row in rows:
            if len(row) > _MAX_EXPORT_COLUMNS:
                raise ValueError(f"Export row exceeds maximum column count ({_MAX_EXPORT_COLUMNS}).")
            for cell in row:
                if cell is not None and len(str(cell).encode("utf-8")) > _MAX_EXPORT_CELL_BYTES:
                    raise ValueError("Export cell exceeds maximum allowed size (32KB).")
        return rows


class SaveQueryRequest(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    question: str = Field(min_length=1, max_length=2000)
    sql_text: str = Field(min_length=1, max_length=10000)
    tags: list[str] = Field(default_factory=list, max_length=10)
