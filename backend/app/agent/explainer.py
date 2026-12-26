from __future__ import annotations

from typing import Any

from app.security.prompt_guard import wrap_untrusted


def _fmt_num(val: float) -> str:
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if abs(val) >= 10_000:
        return f"{val:,.0f}"
    if float(val).is_integer():
        return f"{int(val):,}"
    return f"{val:,.2f}"


def explain_results(
    *,
    question: str,
    columns: list[str],
    column_types: list[str],
    rows: list[list[Any]],
    truncated: bool,
) -> str:
    """Produce a concise, factual explanation grounded strictly in returned rows."""
    if not rows:
        return "Query executed safely and returned 0 matching rows for your tenant scope."

    row_count = len(rows)
    numeric_idxs = [i for i, t in enumerate(column_types) if t == "number"]
    dim_idxs = [i for i, t in enumerate(column_types) if t in ("string", "date")]

    parts = [f"Returned {row_count} row{'s' if row_count != 1 else ''}{' (truncated to safety limit)' if truncated else ''}."]

    if dim_idxs and numeric_idxs:
        d_idx = dim_idxs[0]
        m_idx = numeric_idxs[0]
        m_name = columns[m_idx]
        d_name = columns[d_idx]
        numeric_pairs: list[tuple[str, float]] = []
        for r in rows:
            val = r[m_idx]
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                numeric_pairs.append((str(r[d_idx]), float(val)))
        if numeric_pairs:
            top_label, top_val = max(numeric_pairs, key=lambda p: p[1])
            low_label, low_val = min(numeric_pairs, key=lambda p: p[1])
            total = sum(v for _, v in numeric_pairs)
            safe_top = wrap_untrusted("untrusted_data", top_label).replace("\n", " ")
            parts.append(
                f"Highest {m_name}: {top_label} ({_fmt_num(top_val)})."
                if len(top_label) <= 48 and "<" not in top_label and ">" not in top_label
                else f"Highest {m_name}: {safe_top} ({_fmt_num(top_val)})."
            )
            if row_count > 1:
                parts.append(f"Lowest {m_name}: {low_label} ({_fmt_num(low_val)})." if "<" not in low_label else f"Lowest {m_name}: {_fmt_num(low_val)}.")
            if not any(k in m_name.lower() for k in ("pct", "rate", "avg", "ratio", "margin", "id")):
                parts.append(f"Sum across returned {d_name} rows: {_fmt_num(total)}.")
    elif numeric_idxs:
        m_idx = numeric_idxs[0]
        vals = [float(r[m_idx]) for r in rows if isinstance(r[m_idx], (int, float)) and not isinstance(r[m_idx], bool)]
        if vals:
            parts.append(
                f"{columns[m_idx]} ranges from {_fmt_num(min(vals))} to {_fmt_num(max(vals))}."
                if len(vals) > 1
                else f"{columns[m_idx]} = {_fmt_num(vals[0])}."
            )

    return " ".join(parts)


def recommend_chart(
    *,
    columns: list[str],
    column_types: list[str],
    rows: list[list[Any]],
    question: str = "",
) -> dict[str, Any]:
    """Deterministically recommend the best visualization from column types & cardinality."""
    if not rows or len(columns) < 2:
        return {
            "type": "table",
            "x_key": columns[0] if columns else None,
            "y_keys": [],
            "title": "Query Results",
            "reason": "Insufficient dimensions or rows for a chart.",
        }

    numeric_cols = [
        columns[i]
        for i, t in enumerate(column_types)
        if t == "number" and not columns[i].lower().endswith("_id") and columns[i].lower() != "id"
    ]
    date_cols = [
        columns[i]
        for i, t in enumerate(column_types)
        if t == "date"
        or any(k in columns[i].lower() for k in ("month", "quarter", "date", "year", "week"))
    ]
    cat_cols = [
        columns[i]
        for i, t in enumerate(column_types)
        if t == "string" and columns[i] not in date_cols
    ]

    if not numeric_cols:
        return {
            "type": "table",
            "x_key": columns[0],
            "y_keys": [],
            "title": "Tabular Results",
            "reason": "No numeric metrics detected.",
        }

    ql = question.lower()
    # Time-series -> line or area
    if date_cols and len(rows) >= 2:
        x_key = date_cols[0]
        y_keys = numeric_cols[:3]
        chart_type = "area" if any(k in ql for k in ("cumulative", "growth", "volume", "trend")) and len(y_keys) == 1 else "line"
        return {
            "type": chart_type,
            "x_key": x_key,
            "y_keys": y_keys,
            "title": f"{y_keys[0].replace('_', ' ').title()} Over {x_key.replace('_', ' ').title()}",
            "reason": f"Time-series axis '{x_key}' with {len(rows)} periods.",
        }

    # Low-cardinality share / breakdown -> pie
    if cat_cols:
        x_key = cat_cols[0]
        y_keys = numeric_cols[:2]
        if (
            len(rows) <= 6
            and len(y_keys) == 1
            and not any(k in y_keys[0].lower() for k in ("avg", "pct", "rate", "margin", "ratio"))
            and all(isinstance(r[columns.index(y_keys[0])], (int, float)) and r[columns.index(y_keys[0])] >= 0 for r in rows)
            and any(k in ql for k in ("breakdown", "share", "split", "distribution", "by status", "by method", "by segment", "by channel"))
        ):
            return {
                "type": "pie",
                "x_key": x_key,
                "y_keys": y_keys,
                "title": f"{y_keys[0].replace('_', ' ').title()} by {x_key.replace('_', ' ').title()}",
                "reason": f"Low-cardinality part-to-whole breakdown ({len(rows)} categories).",
            }

        if len(rows) <= 25:
            return {
                "type": "bar",
                "x_key": x_key,
                "y_keys": y_keys,
                "title": f"{y_keys[0].replace('_', ' ').title()} by {x_key.replace('_', ' ').title()}",
                "reason": f"Categorical comparison across {len(rows)} {x_key} values.",
            }

    return {
        "type": "table",
        "x_key": columns[0],
        "y_keys": numeric_cols[:2],
        "title": "Detailed Results",
        "reason": f"High cardinality ({len(rows)} rows) is best explored in the interactive table.",
    }
