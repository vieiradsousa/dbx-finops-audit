import pytest

from dbx_finops_audit.savings import deduplicate, to_float


def job(job_id, amount, ws="w1", cluster=None):
    return {"workspace_id": ws, "job_id": job_id, "cluster_id": cluster, "usd": amount}


def cluster(cluster_id, amount, ws="w1", job_id=None):
    return {"workspace_id": ws, "cluster_id": cluster_id, "job_id": job_id, "usd": amount}


def dedupe(**checks):
    return deduplicate({name: ("usd", rows) for name, rows in checks.items()})


@pytest.mark.parametrize("value,expected", [("12.5", 12.5), (3, 3.0), (None, 0.0), ("n/a", 0.0), ("", 0.0)])
def test_to_float(value, expected):
    assert to_float(value) == expected


def test_distinct_spend_is_summed():
    assert dedupe(a=[cluster("c1", "10"), cluster("c2", "5")], b=[job("j1", "7")]) == {"a": 15.0, "b": 7.0}


def test_same_cluster_in_two_checks_counts_largest_only():
    assert dedupe(a=[cluster("c1", "45")], b=[cluster("c1", "35")]) == {"a": 45.0, "b": 0.0}


def test_job_clusters_overlap_with_the_failed_runs_of_their_job():
    counted = dedupe(failed=[job("j1", "50")], oversized=[cluster("c1", "30", job_id="j1"), cluster("c2", "40", job_id="j1")])
    assert counted == {"failed": 0.0, "oversized": 70.0}


def test_rows_of_one_check_for_the_same_key_are_summed():
    assert dedupe(a=[cluster("c1", "10"), cluster("c1", "20")], b=[cluster("c1", "25")]) == {"a": 30.0, "b": 0.0}


def test_same_id_in_another_workspace_is_not_an_overlap():
    assert dedupe(a=[job("j1", "10", ws="w1")], b=[job("j1", "8", ws="w2")]) == {"a": 10.0, "b": 8.0}


def test_warehouse_does_not_overlap_with_clusters_or_jobs():
    counted = dedupe(a=[cluster("x", "10")], b=[{"warehouse_id": "x", "usd": "20"}], c=[job("x", "5")])
    assert sum(counted.values()) == 35.0


def test_rows_without_ids_are_kept():
    assert dedupe(a=[{"usd": "4"}, {"usd": "6"}], b=[{"usd": "3"}]) == {"a": 10.0, "b": 3.0}


def test_null_savings_and_empty_checks():
    assert dedupe(a=[cluster("c1", None)], b=[]) == {"a": 0.0, "b": 0.0}
