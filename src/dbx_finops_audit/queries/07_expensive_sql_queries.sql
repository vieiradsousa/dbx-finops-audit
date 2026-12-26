-- 07_expensive_sql_queries.sql
SELECT
  compute.warehouse_id AS warehouse_id,
  executed_by,
  COALESCE(client_application, 'unknown') AS client_application,
  COUNT(*) AS executions_30d,
  ROUND(SUM(total_duration_ms) / 3600000.0, 2) AS total_exec_hours,
  ROUND(AVG(total_duration_ms) / 1000.0, 2) AS avg_sec,
  ROUND(SUM(COALESCE(read_bytes, 0)) / (1024.0 * 1024.0 * 1024.0), 2) AS total_read_gb,
  ROUND(SUM(COALESCE(spilled_local_bytes, 0)) / (1024.0 * 1024.0 * 1024.0), 2) AS total_spilled_gb,
  REPLACE(REPLACE(ANY_VALUE(LEFT(statement_text, 100)), '\n', ' '), '|', '/') AS sample_query
FROM system.query.history
WHERE start_time >= CURRENT_DATE() - INTERVAL 30 DAYS
  AND execution_status = 'FINISHED'
  AND compute.warehouse_id IS NOT NULL
GROUP BY 1, 2, 3, LEFT(statement_text, 100)
HAVING total_exec_hours >= 1.0
ORDER BY total_exec_hours DESC
LIMIT 25;
