"""Savings math: sums findings and avoids counting the same spend twice."""

from __future__ import annotations

from collections import defaultdict


def to_float(value: object) -> float:
    """Convert a SQL result cell to a float. NULLs and non-numbers count as 0."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def spend_key(check: str, row: dict) -> tuple:
    """Identify the spend a finding refers to. Findings with the same key overlap.

    A job cluster bills to its job, so an oversized job cluster overlaps with that job's
    failed runs. All-purpose clusters have no job_id and are matched by cluster instead.
    """
    if row.get("job_id"):
        return ("job", row.get("workspace_id"), row["job_id"])
    if row.get("cluster_id"):
        return ("cluster", row.get("workspace_id"), row["cluster_id"])
    if row.get("warehouse_id"):
        return ("warehouse", row["warehouse_id"])
    # Nothing to match on, so treat the check's unidentified rows as their own spend.
    return ("unidentified", check)


def deduplicate(findings: dict[str, tuple[str, list[dict]]]) -> dict[str, float]:
    """Return the savings each check adds to the total.

    `findings` maps a check name to (savings column, rows). Rows within one check cover
    different spend and are summed. When several checks flag the same spend, only the check
    with the largest amount for it counts, so the total can be low but not double counted.
    """
    by_key: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for check, (savings_col, rows) in findings.items():
        for row in rows:
            by_key[spend_key(check, row)][check] += to_float(row.get(savings_col))

    counted = {check: 0.0 for check in findings}
    for amounts in by_key.values():
        winner = max(amounts, key=lambda check: amounts[check])
        counted[winner] += amounts[winner]
    return counted
