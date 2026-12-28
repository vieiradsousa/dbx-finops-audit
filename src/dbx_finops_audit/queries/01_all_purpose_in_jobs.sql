-- 01_all_purpose_in_jobs.sql
-- Billing rows for all-purpose compute carry no job_id, so job task runs are matched to
-- all-purpose clusters by cluster and hour. Each cluster-hour is charged to jobs only for
-- the share of that hour in which job tasks ran, which leaves out interactive and idle time.
WITH task_slices AS (
  SELECT
    workspace_id,
    job_id,
    EXPLODE(compute_ids) AS cluster_id,
    period_start_time,
    period_end_time
  FROM system.lakeflow.job_task_run_timeline
  WHERE period_start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND period_end_time > period_start_time
),
task_hours AS (
  SELECT
    *,
    EXPLODE(SEQUENCE(
      DATE_TRUNC('HOUR', period_start_time),
      DATE_TRUNC('HOUR', period_end_time),
      INTERVAL 1 HOUR
    )) AS usage_hour
  FROM task_slices
),
job_cluster_hours AS (
  SELECT
    workspace_id,
    cluster_id,
    usage_hour,
    COLLECT_SET(job_id) AS job_ids,
    SUM(GREATEST(0, TIMESTAMPDIFF(
      SECOND,
      GREATEST(period_start_time, usage_hour),
      LEAST(period_end_time, usage_hour + INTERVAL 1 HOUR)
    ))) AS job_seconds
  FROM task_hours
  GROUP BY 1, 2, 3
),
cluster_hours AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.cluster_id AS cluster_id,
    DATE_TRUNC('HOUR', u.usage_start_time) AS usage_hour,
    u.sku_name,
    TIMESTAMPDIFF(SECOND, MIN(u.usage_start_time), MAX(u.usage_end_time)) AS cluster_seconds,
    SUM(u.usage_quantity) AS dbus,
    SUM(u.usage_quantity * lp.pricing.default) AS list_cost_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.sku_name LIKE '%ALL_PURPOSE%'
    AND u.usage_metadata.cluster_id IS NOT NULL
  GROUP BY 1, 2, 3, 4
),
job_share AS (
  SELECT
    c.workspace_id,
    c.cluster_id,
    c.sku_name,
    j.job_ids,
    c.dbus,
    c.list_cost_usd,
    LEAST(1.0, j.job_seconds / NULLIF(c.cluster_seconds, 0)) AS share
  FROM cluster_hours c
  JOIN job_cluster_hours j
    ON c.workspace_id = j.workspace_id
    AND c.cluster_id = j.cluster_id
    AND c.usage_hour = j.usage_hour
)
SELECT
  workspace_id,
  cluster_id,
  sku_name,
  SIZE(ARRAY_DISTINCT(FLATTEN(COLLECT_LIST(job_ids)))) AS distinct_jobs,
  ROUND(SUM(dbus * share), 2) AS job_dbus,
  ROUND(SUM(list_cost_usd * share), 2) AS current_30d_cost_usd,
  ROUND(SUM(list_cost_usd * share) * 0.45, 2) AS est_monthly_savings_usd
FROM job_share
GROUP BY 1, 2, 3
HAVING SUM(list_cost_usd * share) > 100
ORDER BY est_monthly_savings_usd DESC
LIMIT 25;
