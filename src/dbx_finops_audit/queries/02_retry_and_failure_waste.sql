-- 02_retry_and_failure_waste.sql
-- A run spans several timeline rows, and only its last row has a result state, so rows are
-- reduced to one per run. Waste is the billed cost of the failed runs themselves.
WITH runs AS (
  SELECT
    workspace_id,
    job_id,
    run_id,
    MAX_BY(result_state, period_end_time) AS final_state,
    SUM(TIMESTAMPDIFF(SECOND, period_start_time, period_end_time)) AS run_seconds
  FROM system.lakeflow.job_run_timeline
  WHERE period_start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
  GROUP BY 1, 2, 3
),
run_costs AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.job_id AS job_id,
    u.usage_metadata.job_run_id AS run_id,
    SUM(u.usage_quantity * lp.pricing.default) AS cost_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.usage_metadata.job_id IS NOT NULL
  GROUP BY 1, 2, 3
),
per_run AS (
  SELECT
    r.workspace_id,
    r.job_id,
    r.run_seconds,
    COALESCE(c.cost_usd, 0) AS cost_usd,
    COALESCE(r.final_state IN ('FAILED', 'ERROR', 'TIMED_OUT', 'CANCELLED'), FALSE) AS is_failed
  FROM runs r
  LEFT JOIN run_costs c
    ON r.workspace_id = c.workspace_id
    AND r.job_id = c.job_id
    AND r.run_id = c.run_id
)
SELECT
  workspace_id,
  job_id,
  COUNT(*) AS total_runs,
  COUNT_IF(is_failed) AS failed_runs,
  ROUND(COUNT_IF(is_failed) * 100.0 / COUNT(*), 1) AS failure_rate_pct,
  ROUND(SUM(IF(is_failed, run_seconds, 0)) / 3600.0, 2) AS failed_hours,
  ROUND(SUM(cost_usd), 2) AS current_30d_cost_usd,
  ROUND(SUM(IF(is_failed, cost_usd, 0)), 2) AS est_wasted_usd
FROM per_run
GROUP BY 1, 2
HAVING COUNT_IF(is_failed) >= 3
  AND SUM(cost_usd) > 100
  AND SUM(IF(is_failed, cost_usd, 0)) > 0
ORDER BY est_wasted_usd DESC
LIMIT 25;
