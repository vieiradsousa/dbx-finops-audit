"""
dbx-finops-audit CLI
Read-only Databricks FinOps & Serverless SQL audit tool.
"""

import argparse
import csv
import importlib.resources
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__

PRO_UPGRADE_URL = "https://github.com/vieiradsousa/dbx-finops-audit#pro"

QUERY_CONFIGS = [
    {
        "name": "01_all_purpose_in_jobs",
        "title": "All-Purpose Compute Burned on Automated Jobs",
        "file": "01_all_purpose_in_jobs.sql",
        "savings_col": "est_monthly_savings_usd",
        "category": "savings",
    },
    {
        "name": "02_retry_and_failure_waste",
        "title": "Failed & Retried Job Runs (Execution Log Waste)",
        "file": "02_retry_and_failure_waste.sql",
        "savings_col": "est_wasted_usd",
        "category": "savings",
    },
    {
        "name": "03_oversized_clusters",
        "title": "Oversized Classic Clusters (Low CPU & Memory)",
        "file": "03_oversized_clusters.sql",
        "savings_col": "est_monthly_savings_usd",
        "category": "savings",
    },
    {
        "name": "04_warehouse_polling_waste",
        "title": "SQL Warehouses Kept Awake by Polling",
        "file": "04_warehouse_polling_waste.sql",
        "savings_col": "est_monthly_savings_usd",
        "category": "savings",
    },
    {
        "name": "05_warehouse_polling_culprits",
        "title": "Drill-Down: Exact Culprits Keeping SQL Warehouses Awake",
        "file": "05_warehouse_polling_culprits.sql",
        "savings_col": None,
        "category": "diagnostic",
    },
    {
        "name": "06_top_spend_by_sku_and_workload",
        "title": "30-Day Spend Breakdown by SKU (Serverless vs. Classic)",
        "file": "06_top_spend_by_sku_and_workload.sql",
        "savings_col": None,
        "category": "diagnostic",
    },
    {
        "name": "07_expensive_sql_queries",
        "title": "Top Heaviest SQL Queries (Execution Hours, Scans & Spill)",
        "file": "07_expensive_sql_queries.sql",
        "savings_col": None,
        "category": "diagnostic",
    },
    {
        "name": "08_untagged_spend",
        "title": "Governance Gap: Untagged 30-Day Spend by SKU",
        "file": "08_untagged_spend.sql",
        "savings_col": None,
        "category": "diagnostic",
    },
]


def load_query_sql(filename: str) -> str:
    return (
        importlib.resources.files("dbx_finops_audit.queries")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )


def run_cli(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def verify_cli(profile: str) -> None:
    rc, out, err = run_cli(["databricks", "--version"])
    if rc != 0:
        print(f"[ERROR] Databricks CLI not found or failed: {err}", file=sys.stderr)
        sys.exit(1)
    print(f"[OK] {out}")

    rc, out, err = run_cli(["databricks", "current-user", "me", "--profile", profile])
    if rc != 0:
        print(f"[ERROR] Could not authenticate with profile '{profile}': {err}", file=sys.stderr)
        sys.exit(1)
    try:
        user = json.loads(out).get("userName", "authenticated user")
    except json.JSONDecodeError:
        user = "authenticated user"
    print(f"[OK] Authenticated as {user} (profile: {profile})")


def execute_statement(profile: str, warehouse_id: str, sql_text: str) -> dict:
    payload = json.dumps({
        "warehouse_id": warehouse_id,
        "statement": sql_text,
        "wait_timeout": "30s",
        "on_wait_timeout": "CONTINUE",
        "disposition": "INLINE",
        "format": "JSON_ARRAY",
    })

    cmd = [
        "databricks", "api", "post", "/api/2.0/sql/statements",
        "--profile", profile,
        "--json", payload,
    ]
    rc, out, err = run_cli(cmd)
    if rc != 0:
        raise RuntimeError(f"CLI post failed: {err or out}")

    resp = json.loads(out)
    statement_id = resp.get("statement_id")
    state = resp.get("status", {}).get("state")

    while state in ("PENDING", "RUNNING"):
        time.sleep(3)
        poll_cmd = [
            "databricks", "api", "get", f"/api/2.0/sql/statements/{statement_id}",
            "--profile", profile,
        ]
        rc, out, err = run_cli(poll_cmd)
        if rc != 0:
            raise RuntimeError(f"CLI poll failed: {err or out}")
        resp = json.loads(out)
        state = resp.get("status", {}).get("state")

    if state != "SUCCEEDED":
        error_msg = resp.get("status", {}).get("error", {}).get("message", f"State: {state}")
        raise RuntimeError(error_msg)

    return resp


def parse_rows(resp: dict) -> tuple[list[str], list[list[str]]]:
    manifest = resp.get("manifest", {})
    columns = [c["name"] for c in manifest.get("schema", {}).get("columns", [])]
    rows = resp.get("result", {}).get("data_array", []) or []
    return columns, rows


def format_markdown_table(columns: list[str], rows: list[list[str]], limit: int = 15) -> str:
    if not columns or not rows:
        return "_No findings detected._"
    subset = rows[:limit]
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join(["---"] * len(columns)) + " |"
    body = [
        "| " + " | ".join("" if v is None else str(v).replace("\n", " ").replace("|", "/") for v in r) + " |"
        for r in subset
    ]
    return "\n".join([header, sep] + body)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="dbx-finops-audit",
        description="Read-only Databricks FinOps & Serverless SQL Audit CLI",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--profile", default="DEFAULT", help="Databricks CLI profile name (default: DEFAULT)")
    parser.add_argument("--warehouse-id", required=True, help="SQL Warehouse ID for executing System Table queries")
    parser.add_argument("--output-dir", default="./outputs", help="Directory to save outputs (default: ./outputs)")
    parser.add_argument("--no-upsell", action="store_true", help="Hide Pro automation footer in CLI output")
    args = parser.parse_args()

    verify_cli(args.profile)

    out_dir = Path(args.output_dir)
    raw_dir = out_dir / "raw"
    csv_dir = out_dir / "csv"
    raw_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)

    total_monthly_savings = 0.0
    summary_rows = []
    savings_sections = []
    diagnostic_sections = []

    for cfg in QUERY_CONFIGS:
        name = cfg["name"]
        title = cfg["title"]
        savings_col = cfg["savings_col"]
        category = cfg["category"]

        print(f"\n[RUN] {name} ...")
        try:
            sql_text = load_query_sql(cfg["file"])
            resp = execute_statement(args.profile, args.warehouse_id, sql_text)

            (raw_dir / f"{name}.json").write_text(json.dumps(resp, indent=2), encoding="utf-8")
            columns, rows = parse_rows(resp)

            with (csv_dir / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                writer.writerows(rows)

            if savings_col and savings_col in columns:
                idx = columns.index(savings_col)
                subtotal = 0.0
                for r in rows:
                    val = r[idx]
                    if val is not None:
                        try:
                            subtotal += float(val)
                        except ValueError:
                            pass
                total_monthly_savings += subtotal
                summary_rows.append((name, "SUCCEEDED", len(rows), f"${subtotal:,.2f}/mo"))
                print(f"  -> SUCCEEDED | {len(rows)} findings | Est. Savings: ${subtotal:,.2f}/mo")
                md_table = format_markdown_table(columns, rows, limit=10)
                savings_sections.append(
                    f"### {title}\n"
                    f"**Findings:** {len(rows)} | **Estimated Monthly Savings:** `${subtotal:,.2f}/mo`\n\n"
                    f"{md_table}\n"
                )
            else:
                summary_rows.append((name, "SUCCEEDED", len(rows), "Diagnostic"))
                print(f"  -> SUCCEEDED | {len(rows)} rows (diagnostic)")
                md_table = format_markdown_table(columns, rows, limit=15)
                diagnostic_sections.append(
                    f"### {title}\n"
                    f"**Rows Returned:** {len(rows)}\n\n"
                    f"{md_table}\n"
                )

        except Exception as exc:
            err_payload = {"query": name, "error": str(exc)}
            (raw_dir / f"{name}_error.json").write_text(json.dumps(err_payload, indent=2), encoding="utf-8")
            summary_rows.append((name, "FAILED", 0, "Error"))
            print(f"  -> FAILED | {exc}", file=sys.stderr)
            target = savings_sections if category == "savings" else diagnostic_sections
            target.append(f"### {title}\n**Status:** FAILED — `{exc}`\n")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    report_content = (
        f"# Databricks 30-Day FinOps Audit Report\n\n"
        f"- **Generated:** {timestamp}\n"
        f"- **Profile:** `{args.profile}`\n"
        f"- **Warehouse ID:** `{args.warehouse_id}`\n\n"
        f"## Executive Summary\n"
        f"- **Total Identified Monthly Savings:** `${total_monthly_savings:,.2f}/mo`\n"
        f"- **Annualized Run-Rate Savings:** `${total_monthly_savings * 12:,.2f}/yr`\n\n"
        f"---\n\n"
        f"## Part 1: Direct Savings Opportunities\n\n"
        + "\n---\n\n".join(savings_sections)
        + "\n---\n\n"
        f"## Part 2: Serverless, Culprit Drill-Downs & Governance Diagnostics\n\n"
        + "\n---\n\n".join(diagnostic_sections)
    )

    report_path = out_dir / "finops_audit_report.md"
    report_path.write_text(report_content, encoding="utf-8")

    print("\n" + "=" * 74)
    print(f"{'Query':<36} {'Status':<12} {'Rows':<8} {'Result'}")
    print("-" * 74)
    for name, status, count, sav in summary_rows:
        print(f"{name:<36} {status:<12} {count:<8} {sav}")
    print("=" * 74)
    print(f"TOTAL ESTIMATED SAVINGS: ${total_monthly_savings:,.2f}/mo (${total_monthly_savings * 12:,.2f}/yr)")
    print(f"Report saved to: {report_path}")

    if not args.no_upsell and total_monthly_savings > 0:
        print("\nWant automated weekly audits, BI-tool culprit checks (Metabase/Looker),")
        print(f"and ready-to-merge Terraform/GitHub PRs? -> {PRO_UPGRADE_URL}")


if __name__ == "__main__":
    main()
