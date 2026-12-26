-- 05_warehouse_polling_culprits.sql
WITH polling_warehouses AS (
  SELECT
    compute.warehouse_id
  FROM system.query.history
  WHERE start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
    AND compute.warehouse_id IS NOT NULL
  GROUP BY 1
  HAVING COUNT(DISTINCT DATE_TRUNC('hour', start_time)) > 400
    AND (AVG(total_duration_ms) / 1000.0) < 3.0
)
SELECT
  q.compute.warehouse_id AS warehouse_id,
  q.executed_by,
  COALESCE(q.client_application, 'unknown') AS client_application,
  COUNT(*) AS query_count,
  COUNT(DISTINCT DATE_TRUNC('hour', q.start_time)) AS active_hours_30d,
  ROUND(AVG(q.total_duration_ms) / 1000.0, 2) AS avg_sec,
  REPLACE(REPLACE(ANY_VALUE(LEFT(q.statement_text, 100)), '\n', ' '), '|', '/') AS sample_query
FROM system.query.history q
JOIN polling_warehouses pw
  ON q.compute.warehouse_id = pw.warehouse_id
WHERE q.start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
GROUP BY 1, 2, 3
HAVING active_hours_30d >= 100
ORDER BY warehouse_id, active_hours_30d DESC, query_count DESC
LIMIT 50;
