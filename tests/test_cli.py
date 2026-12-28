import json
import re
import sys

import pytest

from dbx_finops_audit import cli
from generate_sample_report import SAMPLE_DATA, SAMPLE_PATH, sample_report

SAVINGS_CONFIGS = [cfg for cfg in cli.QUERY_CONFIGS if cfg["category"] == "savings"]


@pytest.fixture
def run_audit(monkeypatch, tmp_path, capsys):
    """Run the CLI against sample data, with chosen checks failing."""
    names = {cli.load_query_sql(cfg["file"]): cfg["name"] for cfg in cli.QUERY_CONFIGS}

    def run(failing=(), drop_column=None):
        def fake_execute(profile, warehouse_id, sql):
            name = names[sql]
            if name in failing:
                raise RuntimeError("PERMISSION_DENIED")
            columns, rows = SAMPLE_DATA[name]
            columns = ["renamed" if c == drop_column else c for c in columns]
            return {"manifest": {"schema": {"columns": [{"name": c} for c in columns]}}, "result": {"data_array": rows}}

        monkeypatch.setattr(cli, "verify_cli", lambda profile: None)
        monkeypatch.setattr(cli, "execute_statement", fake_execute)
        monkeypatch.setattr(sys, "argv", ["dbx-finops-audit", "--warehouse-id", "w", "--output-dir", str(tmp_path)])
        code = cli.main()
        return code, capsys.readouterr(), (tmp_path / "finops_audit_report.md").read_text(encoding="utf-8")

    return run


def test_success_counts_overlap_once(run_audit):
    code, output, report = run_audit()
    assert code == 0
    # 810 + 315 + 102 + 1260. The 700 oversized finding is the cluster already in the 810.
    assert "TOTAL ESTIMATED SAVINGS: $2,487.00/mo ($29,844.00/yr)" in output.out
    assert "counted once: -$700.00/mo" in output.out
    assert "**Estimated Monthly Savings:** `$2,487.00/mo`" in report
    assert "`$700.00/mo` (`$0.00/mo` counted after removing overlap)" in report
    assert "INCOMPLETE" not in output.out + report


def test_report_shows_assumptions(run_audit):
    _, _, report = run_audit()
    assert "estimates, not guaranteed savings" in report
    assert "list prices" in report
    for cfg in SAVINGS_CONFIGS:
        assert cfg["basis"] in report


def test_failed_savings_check_makes_total_incomplete(run_audit, tmp_path):
    code, output, report = run_audit(failing=["04_warehouse_polling_waste"])
    assert code == cli.EXIT_INCOMPLETE != 0
    assert "INCOMPLETE ESTIMATED SAVINGS: $1,227.00/mo" in output.out
    assert "04_warehouse_polling_waste" in output.err
    assert "**Estimated Monthly Savings (INCOMPLETE):** `$1,227.00/mo`" in report
    assert "FAILED: `PERMISSION_DENIED`" in report
    assert json.loads((tmp_path / "raw/04_warehouse_polling_waste_error.json").read_text())["error"] == "PERMISSION_DENIED"


def test_failed_diagnostic_check_fails_the_run_but_keeps_the_total(run_audit):
    code, output, report = run_audit(failing=["07_expensive_sql_queries"])
    assert code == cli.EXIT_INCOMPLETE
    assert "TOTAL ESTIMATED SAVINGS: $2,487.00/mo" in output.out
    assert "total is not affected" in report


def test_missing_savings_column_is_a_failure(run_audit):
    code, output, _ = run_audit(drop_column="est_wasted_usd")
    assert code == cli.EXIT_INCOMPLETE
    assert "INCOMPLETE" in output.out


def test_rerun_clears_stale_files(run_audit, tmp_path):
    name = "04_warehouse_polling_waste"
    run_audit()
    assert (tmp_path / f"csv/{name}.csv").exists()
    run_audit(failing=[name])
    assert not (tmp_path / f"csv/{name}.csv").exists()
    run_audit()
    assert not (tmp_path / f"raw/{name}_error.json").exists()


@pytest.mark.parametrize(
    "error,succeeds,calls",
    [("request timed out after 1m0s", True, 2), ("request timed out after 1m0s", False, 2), ("PERMISSION_DENIED", False, 1)],
)
def test_only_timeouts_are_retried_once(monkeypatch, error, succeeds, calls):
    seen = []

    def fake_run(cmd):
        seen.append(cmd)
        return (0, "{}", "") if succeeds and len(seen) == 2 else (1, "", error)

    monkeypatch.setattr(cli, "run_cli", fake_run)
    rc, _, _ = cli.run_api(["databricks"])
    assert (rc == 0, len(seen)) == (succeeds, calls)


@pytest.mark.parametrize("cfg", SAVINGS_CONFIGS, ids=lambda cfg: cfg["name"])
def test_documented_rate_matches_sql(cfg):
    rates = re.findall(r"\* (0\.\d+), 2\) AS est_", cli.load_query_sql(cfg["file"]))
    assert [float(rate) for rate in rates] == ([cfg["rate"]] if cfg["rate"] else [])
    if cfg["rate"]:
        assert cfg["basis"].startswith(f"{cfg['rate']:.0%} ")


def test_failure_states_match_databricks_names():
    sql = cli.load_query_sql("02_retry_and_failure_waste.sql")
    assert "('FAILED', 'ERROR', 'TIMED_OUT', 'CANCELLED')" in sql


def test_sample_report_is_current():
    assert SAMPLE_PATH.read_text(encoding="utf-8") == sample_report()
