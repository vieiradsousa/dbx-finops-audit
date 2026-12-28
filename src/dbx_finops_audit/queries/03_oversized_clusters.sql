-- 03_oversized_clusters.sql
WITH cluster_util AS (
  SELECT
    workspace_id,
    cluster_id,
    AVG(cpu_user_percent + cpu_system_percent) AS avg_cpu_pct,
    PERCENTILE(cpu_user_percent + cpu_system_percent, 0.95) AS p95_cpu_pct,
    AVG(mem_used_percent) AS avg_mem_pct,
    COUNT(*) AS sample_minutes
  FROM system.compute.node_timeline
  WHERE start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
  GROUP BY 1, 2
  HAVING sample_minutes > 120
    AND avg_cpu_pct < 20
    AND p95_cpu_pct < 50
    AND avg_mem_pct < 40
),
cluster_cost AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.cluster_id,
    MAX(u.usage_metadata.job_id) AS job_id,
    SUM(u.usage_quantity * lp.pricing.default) AS cost_30d_usd
  FROM system.billing.usage u
  JOIN system.billing.list_prices lp
    ON u.sku_name = lp.sku_name
    AND u.cloud = lp.cloud
    AND u.usage_end_time >= lp.price_start_time
    AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
  WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND u.usage_metadata.cluster_id IS NOT NULL
  GROUP BY 1, 2
)
SELECT
  u.workspace_id,
  u.cluster_id,
  c.job_id,
  ROUND(u.avg_cpu_pct, 1) AS avg_cpu_pct,
  ROUND(u.p95_cpu_pct, 1) AS p95_cpu_pct,
  ROUND(u.avg_mem_pct, 1) AS avg_mem_pct,
  ROUND(c.cost_30d_usd, 2) AS current_30d_cost_usd,
  ROUND(c.cost_30d_usd * 0.35, 2) AS est_monthly_savings_usd
FROM cluster_util u
JOIN cluster_cost c
  ON u.workspace_id = c.workspace_id AND u.cluster_id = c.cluster_id
WHERE c.cost_30d_usd > 200
ORDER BY est_monthly_savings_usd DESC
LIMIT 25;
