-- 08_untagged_spend.sql
SELECT
  u.sku_name,
  CASE
    WHEN u.custom_tags IS NULL OR SIZE(u.custom_tags) = 0 THEN 'UNTAGGED'
    ELSE 'TAGGED'
  END AS tag_status,
  ROUND(SUM(u.usage_quantity), 2) AS total_dbus,
  ROUND(SUM(u.usage_quantity * lp.pricing.default), 2) AS list_cost_30d_usd
FROM system.billing.usage u
JOIN system.billing.list_prices lp
  ON u.sku_name = lp.sku_name
  AND u.cloud = lp.cloud
  AND u.usage_end_time >= lp.price_start_time
  AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
GROUP BY 1, 2
HAVING tag_status = 'UNTAGGED' AND list_cost_30d_usd > 100
ORDER BY list_cost_30d_usd DESC
LIMIT 25;
