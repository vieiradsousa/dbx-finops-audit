> **Sample output.** Every ID, name, query and number below is made up.

# Databricks 30-Day FinOps Audit Report

- **Generated:** 2026-01-31 09:00:00 UTC
- **Profile:** `DEFAULT`
- **Warehouse ID:** `example-warehouse-1`

## Executive Summary
- **Estimated Monthly Savings:** `$2,487.00/mo`
- **Estimated Annualized Savings:** `$29,844.00/yr`
- **Overlap Removed:** `$700.00/mo` was flagged by more than one check and is counted once.

### How Savings Are Estimated
These are estimates, not guaranteed savings. Costs are Databricks list prices for the last 30 days. They leave out negotiated discounts and cloud provider charges for classic compute.

| Check | Assumption |
| --- | --- |
| All-Purpose Compute Burned on Automated Jobs | 45% of the list cost of job hours on all-purpose compute, assuming the jobs move to job compute. |
| Failed & Retried Job Runs (Execution Log Waste) | 100% of the list cost of failed, timed-out and cancelled runs, assuming all of them were avoidable. |
| Oversized Classic Clusters (Low CPU & Memory) | 35% of the cluster's list cost, assuming it moves to a smaller size. |
| SQL Warehouses Kept Awake by Polling | 30% of the warehouse's list cost, assuming polling is reduced so it can auto-stop. |

When several checks flag the same job or cluster, only the largest amount counts toward the total. The all-purpose, failed run and oversized cluster checks return their top 25 findings at most.

---

## Part 1: Direct Savings Opportunities

### All-Purpose Compute Burned on Automated Jobs
**Findings:** 1 | **Estimated Monthly Savings:** `$810.00/mo`

| workspace_id | cluster_id | sku_name | distinct_jobs | job_dbus | current_30d_cost_usd | est_monthly_savings_usd |
| --- | --- | --- | --- | --- | --- | --- |
| 1000000000000001 | 0101-000000-example1 | PREMIUM_ALL_PURPOSE_COMPUTE | 4 | 3272.73 | 1800.00 | 810.00 |

---

### Failed & Retried Job Runs (Execution Log Waste)
**Findings:** 2 | **Estimated Monthly Savings:** `$417.00/mo`

| workspace_id | job_id | total_runs | failed_runs | failure_rate_pct | failed_hours | current_30d_cost_usd | est_wasted_usd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1000000000000001 | 111111 | 720 | 96 | 13.3 | 61.50 | 2100.00 | 315.00 |
| 1000000000000001 | 222222 | 30 | 6 | 20.0 | 9.20 | 480.00 | 102.00 |

---

### Oversized Classic Clusters (Low CPU & Memory)
**Findings:** 1 | **Estimated Monthly Savings:** `$700.00/mo` (`$0.00/mo` counted after removing overlap)

| workspace_id | cluster_id | job_id | avg_cpu_pct | p95_cpu_pct | avg_mem_pct | current_30d_cost_usd | est_monthly_savings_usd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1000000000000001 | 0101-000000-example1 |  | 8.4 | 31.0 | 22.7 | 2000.00 | 700.00 |

---

### SQL Warehouses Kept Awake by Polling
**Findings:** 1 | **Estimated Monthly Savings:** `$1,260.00/mo`

| warehouse_id | query_count | active_hours_30d | avg_sec_per_query | current_30d_cost_usd | est_monthly_savings_usd |
| --- | --- | --- | --- | --- | --- |
| example-warehouse-1 | 86400 | 720 | 0.41 | 4200.00 | 1260.00 |

---

## Part 2: Serverless, Culprit Drill-Downs & Governance Diagnostics

### Drill-Down: Exact Culprits Keeping SQL Warehouses Awake
**Rows Returned:** 2

| warehouse_id | executed_by | client_application | query_count | active_hours_30d | avg_sec | sample_query |
| --- | --- | --- | --- | --- | --- | --- |
| example-warehouse-1 | bi-service@example.com | Example BI Tool | 79200 | 720 | 0.32 | SELECT 1 |
| example-warehouse-1 | analyst@example.com | Databricks SQL Dashboard | 7200 | 210 | 1.40 | SELECT region, SUM(amount) FROM demo.sales GROUP BY region |

---

### 30-Day Spend Breakdown by SKU (Serverless vs. Classic)
**Rows Returned:** 3

| sku_name | distinct_workloads | total_dbus | list_cost_30d_usd |
| --- | --- | --- | --- |
| PREMIUM_SERVERLESS_SQL_COMPUTE | 3 | 9000.00 | 6300.00 |
| PREMIUM_JOBS_COMPUTE | 48 | 26000.00 | 3900.00 |
| PREMIUM_ALL_PURPOSE_COMPUTE | 2 | 3636.36 | 2000.00 |

---

### Top Heaviest SQL Queries (Execution Hours, Scans & Spill)
**Rows Returned:** 1

| warehouse_id | executed_by | client_application | executions_30d | total_exec_hours | avg_sec | total_read_gb | total_spilled_gb | sample_query |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| example-warehouse-2 | etl@example.com | Example Scheduler | 720 | 38.00 | 190.00 | 5120.00 | 240.00 | MERGE INTO demo.orders USING demo.orders_staging ON orders.id = orders_staging.id |

---

### Governance Gap: Untagged 30-Day Spend by SKU
**Rows Returned:** 1

| sku_name | tag_status | total_dbus | list_cost_30d_usd |
| --- | --- | --- | --- |
| PREMIUM_SERVERLESS_SQL_COMPUTE | UNTAGGED | 2500.00 | 1750.00 |
