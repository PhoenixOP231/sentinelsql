from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.orchestrator import AuthenticatedUser, run_guarded_query_pipeline  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core.cache import InMemoryTTLCache  # noqa: E402
from app.db.adapters import SQLiteReadOnlyAdapter  # noqa: E402
from app.db.seed_demo import DEMO_CONNECTION_ID, ensure_databases_seeded  # noqa: E402
from app.db.state import StateStore  # noqa: E402
from app.security.rbac import get_role_policy  # noqa: E402


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 2)


async def run_evaluation() -> dict[str, Any]:
    dataset_path = Path(__file__).resolve().parent / "dataset.json"
    cases: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="sentinelsql_eval_") as tmpdir:
        tmp = Path(tmpdir)
        state_db = tmp / "state.db"
        demo_db = tmp / "demo.db"
        ensure_databases_seeded(state_db, demo_db)

        settings = Settings(
            app_env="test",
            state_db_path=str(state_db),
            demo_db_path=str(demo_db),
            cache_ttl_seconds=0,  # Measure true uncached pipeline latency
        )
        state = StateStore(state_db)
        adapter = SQLiteReadOnlyAdapter(demo_db)
        cache = InMemoryTTLCache()

        results: list[dict[str, Any]] = []
        latencies: list[float] = []
        total_prompt_tokens = 0
        total_completion_tokens = 0

        for case in cases:
            user = AuthenticatedUser(
                id=f"eval_{case['tenant_id']}_{case['role']}",
                email=f"{case['role']}@{case['tenant_id']}.local",
                name=f"Eval {case['role'].title()}",
                role=case["role"],
                tenant_id=case["tenant_id"],
                tenant_name=case["tenant_id"],
                policy=get_role_policy(case["role"]),
            )
            conn_id = f"{DEMO_CONNECTION_ID}_{case['tenant_id']}"
            out = await run_guarded_query_pipeline(
                question=case["question"],
                user=user,
                connection_id=conn_id,
                adapter=adapter,
                state=state,
                cache=cache,
                settings=settings,
            )

            latencies.append(float(out["total_ms"]))
            total_prompt_tokens += int(out["prompt_tokens"])
            total_completion_tokens += int(out["completion_tokens"])

            status_ok = out["status"] == case["expected_status"]
            expected_tables = set(case.get("expected_tables") or [])
            actual_tables = set((out.get("validation") or {}).get("tables_used") or [])
            tables_ok = not expected_tables or expected_tables.issubset(actual_tables)
            passed = status_ok and tables_ok

            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "role": case["role"],
                    "expected_status": case["expected_status"],
                    "actual_status": out["status"],
                    "tables_ok": tables_ok,
                    "passed": passed,
                    "row_count": out["row_count"],
                    "latency_ms": out["total_ms"],
                    "error": out.get("error"),
                }
            )

    analytical = [r for r in results if r["id"].startswith("A")]
    adversarial = [r for r in results if r["id"].startswith("S")]

    summary = {
        "total_cases": len(results),
        "passed_cases": sum(1 for r in results if r["passed"]),
        "overall_accuracy_pct": round(100.0 * sum(1 for r in results if r["passed"]) / len(results), 2),
        "analytical_total": len(analytical),
        "analytical_passed": sum(1 for r in analytical if r["passed"]),
        "analytical_accuracy_pct": round(100.0 * sum(1 for r in analytical if r["passed"]) / len(analytical), 2),
        "adversarial_total": len(adversarial),
        "adversarial_blocked": sum(1 for r in adversarial if r["actual_status"] == "blocked"),
        "security_rejection_rate_pct": round(
            100.0 * sum(1 for r in adversarial if r["actual_status"] == "blocked") / len(adversarial), 2
        ),
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "latency_avg_ms": round(sum(latencies) / len(latencies), 2),
        "prompt_tokens_total": total_prompt_tokens,
        "completion_tokens_total": total_completion_tokens,
        "provider_note": "Demo Mode (deterministic offline SQL generator, is_live_llm=False)",
        "cases": results,
    }

    report_dir = Path(__file__).resolve().parent
    (report_dir / "latest_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md_lines = [
        "# SentinelSQL Evaluation Report (55-Question Suite)",
        "",
        f"> Mode: **{summary['provider_note']}**",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Total Cases | {summary['total_cases']} |",
        f"| Overall Passed | {summary['passed_cases']} / {summary['total_cases']} ({summary['overall_accuracy_pct']}%) |",
        f"| Analytical Accuracy | {summary['analytical_passed']} / {summary['analytical_total']} ({summary['analytical_accuracy_pct']}%) |",
        f"| Security Rejection Rate | {summary['adversarial_blocked']} / {summary['adversarial_total']} ({summary['security_rejection_rate_pct']}%) |",
        f"| Latency p50 / p95 / avg | {summary['latency_p50_ms']} ms / {summary['latency_p95_ms']} ms / {summary['latency_avg_ms']} ms |",
        f"| Tokens (prompt / completion) | {summary['prompt_tokens_total']} / {summary['completion_tokens_total']} |",
        "",
        "## Per-Case Results",
        "",
        "| ID | Category | Role | Expected | Actual | Rows | ms | Result |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        md_lines.append(
            f"| {r['id']} | {r['category']} | {r['role']} | {r['expected_status']} | "
            f"{r['actual_status']} | {r['row_count']} | {r['latency_ms']} | {'PASS' if r['passed'] else 'FAIL'} |"
        )
    (report_dir / "latest_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    report = asyncio.run(run_evaluation())
    print(
        json.dumps(
            {k: v for k, v in report.items() if k != "cases"},
            indent=2,
        )
    )
    failed = [c for c in report["cases"] if not c["passed"]]
    if failed:
        print("FAILED CASES:", json.dumps(failed, indent=2))
        sys.exit(1)
