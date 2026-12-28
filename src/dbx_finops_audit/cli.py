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
from .savings import deduplicate, to_float

PRO_UPGRADE_URL = "https://github.com/vieiradsousa/dbx-finops-audit#pro"

EXIT_INCOMPLETE = 3

QUERY_CONFIGS = [
    {
        "name": "01_all_purpose_in_jobs",
        "title": "All-Purpose Compute Burned on Automated Jobs",
        "file": "01_all_purpose_in_jobs.sql",
        "rate": 0.45,
        "basis": "45% of the list cost of job hours on all-purpose compute, assuming the jobs move to job compute.",
        "savings_col": "est_monthly_savings_usd",
        "category": "savings",
    },
    {
        "name": "02_retry_and_failure_waste",
        "title": "Failed & Retried Job Runs (Execution Log Waste)",
        "file": "02_retry_and_failure_waste.sql",
        "rate": None,
        "basis": "100% of the list cost of failed, timed-out and cancelled runs, assuming all of them were avoidable.",
        "savings_col": "est_wasted_usd",
        "category": "savings",
    },
    {
        "name": "03_oversized_clusters",
        "title": "Oversized Classic Clusters (Low CPU & Memory)",
        "file": "03_oversized_clusters.sql",
        "rate": 0.35,
        "basis": "35% of the cluster's list cost, assuming it moves to a smaller size.",
        "savings_col": "est_monthly_savings_usd",
        "category": "savings",
    },
    {
        "name": "04_warehouse_polling_waste",
        "title": "SQL Warehouses Kept Awake by Polling",
        "file": "04_warehouse_polling_waste.sql",
        "rate": 0.30,
        "basis": "30% of the warehouse's list cost, assuming polling is reduced so it can auto-stop.",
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


def run_api(cmd: list[str]) -> tuple[int, str, str]:
    """Run a Databricks API call, retrying once if the request times out.

    Every statement is a read-only SELECT, so sending one twice is safe.
    """
    rc, out, err = run_cli(cmd)
    if rc != 0 and "timed out" in (err or out):
        rc, out, err = run_cli(cmd)
    return rc, out, err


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
    rc, out, err = run_api(cmd)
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
        rc, out, err = run_api(poll_cmd)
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


def run_check(cfg: dict, profile: str, warehouse_id: str, raw_dir: Path, csv_dir: Path) -> dict:
    """Run one query, save its raw output, and return its columns, rows and any error."""
    name = cfg["name"]
    result = {"cfg": cfg, "columns": [], "rows": [], "error": None}
    raw_path = raw_dir / f"{name}.json"
    csv_path = csv_dir / f"{name}.csv"
    error_path = raw_dir / f"{name}_error.json"
    # Clear this check's files from an earlier run so stale results can't be mistaken for new ones.
    for path in (raw_path, csv_path, error_path):
        path.unlink(missing_ok=True)
    try:
        resp = execute_statement(profile, warehouse_id, load_query_sql(cfg["file"]))
        columns, rows = parse_rows(resp)
        if cfg["savings_col"] and cfg["savings_col"] not in columns:
            raise RuntimeError(f"Result has no '{cfg['savings_col']}' column")
        raw_path.write_text(json.dumps(resp, indent=2), encoding="utf-8")
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)
        result["columns"], result["rows"] = columns, rows
    except Exception as exc:
        result["error"] = str(exc) or type(exc).__name__
        error_path.write_text(json.dumps({"query": name, "error": result["error"]}, indent=2), encoding="utf-8")
    return result


def summarize(results: list[dict]) -> dict:
    """Work out the savings each check found, what counts toward the total, and what failed."""
    findings = {}
    found = {}
    for res in results:
        cfg = res["cfg"]
        if cfg["category"] != "savings" or res["error"]:
            continue
        rows = [dict(zip(res["columns"], row)) for row in res["rows"]]
        findings[cfg["name"]] = (cfg["savings_col"], rows)
        found[cfg["name"]] = sum(to_float(row[cfg["savings_col"]]) for row in rows)
    counted = deduplicate(findings)
    failed = [res["cfg"] for res in results if res["error"]]
    return {
        "found": found,
        "counted": counted,
        "total": sum(counted.values()),
        "overlap": sum(found.values()) - sum(counted.values()),
        "failed": [cfg["name"] for cfg in failed],
        # Diagnostic checks add nothing to the total, so only a failed savings check affects it.
        "total_incomplete": any(cfg["category"] == "savings" for cfg in failed),
    }


def build_report(results: list[dict], summary: dict, profile: str, warehouse_id: str, timestamp: str) -> str:
    total = summary["total"]
    incomplete = " (INCOMPLETE)" if summary["total_incomplete"] else ""
    lines = [
        "# Databricks 30-Day FinOps Audit Report",
        "",
        f"- **Generated:** {timestamp}",
        f"- **Profile:** `{profile}`",
        f"- **Warehouse ID:** `{warehouse_id}`",
        "",
        "## Executive Summary",
    ]
    if summary["failed"]:
        effect = (
            "The savings total leaves out failed savings checks, so it is incomplete."
            if summary["total_incomplete"]
            else "The savings total is not affected, because only diagnostic checks failed."
        )
        lines += [f"> **WARNING:** {len(summary['failed'])} check(s) failed: {', '.join(summary['failed'])}. {effect}", ""]
    lines += [
        f"- **Estimated Monthly Savings{incomplete}:** `${total:,.2f}/mo`",
        f"- **Estimated Annualized Savings{incomplete}:** `${total * 12:,.2f}/yr`",
    ]
    if summary["overlap"] >= 0.01:
        lines.append(
            f"- **Overlap Removed:** `${summary['overlap']:,.2f}/mo` was flagged by more than one check and is counted once."
        )
    lines += [
        "",
        "### How Savings Are Estimated",
        "These are estimates, not guaranteed savings. Costs are Databricks list prices for the last 30 days. "
        "They leave out negotiated discounts and cloud provider charges for classic compute.",
        "",
        "| Check | Assumption |",
        "| --- | --- |",
    ]
    lines += [f"| {cfg['title']} | {cfg['basis']} |" for cfg in QUERY_CONFIGS if cfg["category"] == "savings"]
    lines += [
        "",
        "When several checks flag the same job or cluster, only the largest amount counts toward the total. "
        "The all-purpose, failed run and oversized cluster checks return their top 25 findings at most.",
        "",
        "---",
        "",
    ]

    parts = (
        ("savings", "## Part 1: Direct Savings Opportunities", 10),
        ("diagnostic", "## Part 2: Serverless, Culprit Drill-Downs & Governance Diagnostics", 15),
    )
    for category, heading, limit in parts:
        sections = []
        for res in results:
            cfg = res["cfg"]
            if cfg["category"] != category:
                continue
            section = f"### {cfg['title']}\n"
            if res["error"]:
                section += f"**Status:** FAILED: `{res['error']}`\n"
            else:
                table = format_markdown_table(res["columns"], res["rows"], limit=limit)
                if category == "savings":
                    found = summary["found"][cfg["name"]]
                    counted = summary["counted"][cfg["name"]]
                    section += f"**Findings:** {len(res['rows'])} | **Estimated Monthly Savings:** `${found:,.2f}/mo`"
                    if found - counted >= 0.01:
                        section += f" (`${counted:,.2f}/mo` counted after removing overlap)"
                else:
                    section += f"**Rows Returned:** {len(res['rows'])}"
                section += f"\n\n{table}\n"
            sections.append(section)
        lines += [heading, "", "\n---\n\n".join(sections)]
        if category == "savings":
            lines += ["---", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="dbx-finops-audit",
        description="Read-only Databricks FinOps & Serverless SQL Audit CLI",
        epilog=f"Exit codes: 0 = all checks ran, 1 = Databricks CLI or login problem, "
        f"2 = bad arguments, {EXIT_INCOMPLETE} = at least one check failed.",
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

    results = []
    for cfg in QUERY_CONFIGS:
        print(f"\n[RUN] {cfg['name']} ...")
        res = run_check(cfg, args.profile, args.warehouse_id, raw_dir, csv_dir)
        results.append(res)
        if res["error"]:
            print(f"  -> FAILED | {res['error']}", file=sys.stderr)
        else:
            print(f"  -> SUCCEEDED | {len(res['rows'])} rows")

    summary = summarize(results)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    report_path = out_dir / "finops_audit_report.md"
    report_path.write_text(
        build_report(results, summary, args.profile, args.warehouse_id, timestamp), encoding="utf-8"
    )

    print("\n" + "=" * 74)
    print(f"{'Query':<36} {'Status':<12} {'Rows':<8} {'Est. savings'}")
    print("-" * 74)
    for res in results:
        name = res["cfg"]["name"]
        if res["error"]:
            status, outcome = "FAILED", "Unknown"
        elif res["cfg"]["category"] == "savings":
            status, outcome = "SUCCEEDED", f"${summary['found'][name]:,.2f}/mo"
        else:
            status, outcome = "SUCCEEDED", "Diagnostic"
        print(f"{name:<36} {status:<12} {len(res['rows']):<8} {outcome}")
    print("=" * 74)
    if summary["overlap"] >= 0.01:
        print(f"Overlap between checks, counted once: -${summary['overlap']:,.2f}/mo")
    label = "INCOMPLETE ESTIMATED SAVINGS" if summary["total_incomplete"] else "TOTAL ESTIMATED SAVINGS"
    total = summary["total"]
    print(f"{label}: ${total:,.2f}/mo (${total * 12:,.2f}/yr)")
    print("Estimate from list prices and fixed savings rates. See the report for the assumptions.")
    print(f"Report saved to: {report_path}")

    if summary["failed"]:
        print(f"\n[WARNING] {len(summary['failed'])} check(s) failed: {', '.join(summary['failed'])}", file=sys.stderr)

    if not args.no_upsell and total > 0:
        print("\nWant automated weekly audits, BI-tool culprit checks (Metabase/Looker),")
        print(f"and ready-to-merge Terraform/GitHub PRs? -> {PRO_UPGRADE_URL}")

    return EXIT_INCOMPLETE if summary["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
