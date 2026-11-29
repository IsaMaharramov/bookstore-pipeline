SELECT d.year,
       d.month,
       d.month_name,
       COALESCE(SUM(f.revenue) FILTER (WHERE f.status = 'completed'), 0) AS revenue,
       COUNT(*) FILTER (WHERE f.status = 'completed') AS completed_orders,
       COUNT(*) AS orders_placed
FROM fact_orders AS f
JOIN dim_date AS d ON d.date_key = f.date_key
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month;
