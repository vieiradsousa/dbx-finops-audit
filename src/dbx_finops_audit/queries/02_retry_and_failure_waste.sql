-- 02_retry_and_failure_waste.sql
WITH failed_runs AS (
  SELECT
    workspace_id,
    job_id,
    COUNT(*) AS total_runs,
    SUM(CASE WHEN result_state IN ('FAILED', 'TIMEDOUT', 'CANCELED') THEN 1 ELSE 0 END) AS failed_runs,
    ROUND(SUM(CASE WHEN result_state IN ('FAILED', 'TIMEDOUT', 'CANCELED')
              THEN TIMESTAMPDIFF(SECOND, period_start_time, period_end_time) ELSE 0 END) / 3600.0, 2) AS failed_hours
  FROM system.lakeflow.job_run_timeline
  WHERE period_start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
  GROUP BY 1, 2
  HAVING failed_runs >= 3
),
job_costs AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.job_id,
    SUM(u.usage_quantity * lp.pricing.default) AS total_30d_cost_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.usage_metadata.job_id IS NOT NULL
  GROUP BY 1, 2
)
SELECT
  f.workspace_id,
  f.job_id,
  f.total_runs,
  f.failed_runs,
  ROUND(f.failed_runs * 100.0 / f.total_runs, 1) AS failure_rate_pct,
  f.failed_hours,
  ROUND(c.total_30d_cost_usd * (f.failed_runs * 1.0 / f.total_runs), 2) AS est_wasted_usd
FROM failed_runs f
JOIN job_costs c
  ON f.workspace_id = c.workspace_id AND f.job_id = c.job_id
WHERE c.total_30d_cost_usd > 100
ORDER BY est_wasted_usd DESC
LIMIT 25;
