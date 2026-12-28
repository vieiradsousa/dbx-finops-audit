"""Regenerate examples/sample_report.md from made-up data.

Usage: python examples/generate_sample_report.py
"""

from pathlib import Path

from dbx_finops_audit.cli import QUERY_CONFIGS, build_report, summarize

SAMPLE_PATH = Path(__file__).with_name("sample_report.md")
WS = "1000000000000001"

SAMPLE_DATA = {
    "01_all_purpose_in_jobs": (
        ["workspace_id", "cluster_id", "sku_name", "distinct_jobs", "job_dbus", "current_30d_cost_usd", "est_monthly_savings_usd"],
        [[WS, "0101-000000-example1", "PREMIUM_ALL_PURPOSE_COMPUTE", "4", "3272.73", "1800.00", "810.00"]],
    ),
    "02_retry_and_failure_waste": (
        ["workspace_id", "job_id", "total_runs", "failed_runs", "failure_rate_pct", "failed_hours", "current_30d_cost_usd", "est_wasted_usd"],
        [
            [WS, "111111", "720", "96", "13.3", "61.50", "2100.00", "315.00"],
            [WS, "222222", "30", "6", "20.0", "9.20", "480.00", "102.00"],
        ],
    ),
    "03_oversized_clusters": (
        ["workspace_id", "cluster_id", "job_id", "avg_cpu_pct", "p95_cpu_pct", "avg_mem_pct", "current_30d_cost_usd", "est_monthly_savings_usd"],
        [[WS, "0101-000000-example1", None, "8.4", "31.0", "22.7", "2000.00", "700.00"]],
    ),
    "04_warehouse_polling_waste": (
        ["warehouse_id", "query_count", "active_hours_30d", "avg_sec_per_query", "current_30d_cost_usd", "est_monthly_savings_usd"],
        [["example-warehouse-1", "86400", "720", "0.41", "4200.00", "1260.00"]],
    ),
    "05_warehouse_polling_culprits": (
        ["warehouse_id", "executed_by", "client_application", "query_count", "active_hours_30d", "avg_sec", "sample_query"],
        [
            ["example-warehouse-1", "bi-service@example.com", "Example BI Tool", "79200", "720", "0.32", "SELECT 1"],
            ["example-warehouse-1", "analyst@example.com", "Databricks SQL Dashboard", "7200", "210", "1.40", "SELECT region, SUM(amount) FROM demo.sales GROUP BY region"],
        ],
    ),
    "06_top_spend_by_sku_and_workload": (
        ["sku_name", "distinct_workloads", "total_dbus", "list_cost_30d_usd"],
        [
            ["PREMIUM_SERVERLESS_SQL_COMPUTE", "3", "9000.00", "6300.00"],
            ["PREMIUM_JOBS_COMPUTE", "48", "26000.00", "3900.00"],
            ["PREMIUM_ALL_PURPOSE_COMPUTE", "2", "3636.36", "2000.00"],
        ],
    ),
    "07_expensive_sql_queries": (
        ["warehouse_id", "executed_by", "client_application", "executions_30d", "total_exec_hours", "avg_sec", "total_read_gb", "total_spilled_gb", "sample_query"],
        [["example-warehouse-2", "etl@example.com", "Example Scheduler", "720", "38.00", "190.00", "5120.00", "240.00", "MERGE INTO demo.orders USING demo.orders_staging ON orders.id = orders_staging.id"]],
    ),
    "08_untagged_spend": (
        ["sku_name", "tag_status", "total_dbus", "list_cost_30d_usd"],
        [["PREMIUM_SERVERLESS_SQL_COMPUTE", "UNTAGGED", "2500.00", "1750.00"]],
    ),
}


def sample_results() -> list[dict]:
    return [
        {"cfg": cfg, "columns": SAMPLE_DATA[cfg["name"]][0], "rows": SAMPLE_DATA[cfg["name"]][1], "error": None}
        for cfg in QUERY_CONFIGS
    ]


def sample_report() -> str:
    results = sample_results()
    report = build_report(results, summarize(results), "DEFAULT", "example-warehouse-1", "2026-01-31 09:00:00 UTC")
    return "> **Sample output.** Every ID, name, query and number below is made up.\n\n" + report


if __name__ == "__main__":
    SAMPLE_PATH.write_text(sample_report(), encoding="utf-8")
    print(f"Wrote {SAMPLE_PATH}")
