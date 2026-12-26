-- 01_all_purpose_in_jobs.sql
WITH priced_usage AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.job_id,
    u.usage_metadata.cluster_id,
    u.sku_name,
    SUM(u.usage_quantity) AS total_dbus,
    SUM(u.usage_quantity * lp.pricing.default) AS list_cost_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.sku_name LIKE '%ALL_PURPOSE%'
    AND u.usage_metadata.job_id IS NOT NULL
  GROUP BY 1, 2, 3, 4
)
SELECT
  workspace_id,
  job_id,
  cluster_id,
  sku_name,
  ROUND(total_dbus, 2) AS total_dbus,
  ROUND(list_cost_usd, 2) AS current_30d_cost_usd,
  ROUND(list_cost_usd * 0.45, 2) AS est_monthly_savings_usd
FROM priced_usage
WHERE list_cost_usd > 100
ORDER BY est_monthly_savings_usd DESC
LIMIT 25;
