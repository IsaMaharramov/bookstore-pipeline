SELECT c.city,
       SUM(f.revenue) AS revenue,
       COUNT(DISTINCT f.customer_id) FILTER (WHERE f.customer_id <> 'UNKNOWN') AS customers
FROM fact_orders AS f
JOIN dim_customer AS c ON c.customer_id = f.customer_id
WHERE f.status = 'completed'
GROUP BY c.city
ORDER BY revenue DESC;
