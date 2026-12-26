-- 04_warehouse_polling_waste.sql
WITH wh_activity AS (
  SELECT
    compute.warehouse_id,
    COUNT(*) AS query_count,
    COUNT(DISTINCT DATE_TRUNC('hour', start_time)) AS active_hours_30d,
    AVG(total_duration_ms) / 1000.0 AS avg_sec_per_query
  FROM system.query.history
  WHERE start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND compute.warehouse_id IS NOT NULL
  GROUP BY 1
  HAVING active_hours_30d > 400
    AND avg_sec_per_query < 3.0
),
wh_cost AS (
  SELECT
    u.usage_metadata.warehouse_id,
    SUM(u.usage_quantity * lp.pricing.default) AS cost_30d_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.usage_metadata.warehouse_id IS NOT NULL
  GROUP BY 1
)
SELECT
  a.warehouse_id,
  a.query_count,
  a.active_hours_30d,
  ROUND(a.avg_sec_per_query, 2) AS avg_sec_per_query,
  ROUND(c.cost_30d_usd, 2) AS current_30d_cost_usd,
  ROUND(c.cost_30d_usd * 0.30, 2) AS est_monthly_savings_usd
FROM wh_activity a
JOIN wh_cost c ON a.warehouse_id = c.warehouse_id
WHERE c.cost_30d_usd > 200
ORDER BY est_monthly_savings_usd DESC;
