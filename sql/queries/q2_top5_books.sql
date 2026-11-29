SELECT p.product_id,
       p.title,
       p.category,
       SUM(f.quantity) AS units_sold,
       SUM(f.revenue) AS revenue
FROM fact_orders AS f
JOIN dim_product AS p ON p.product_id = f.product_id
WHERE f.status = 'completed'
  AND p.product_id <> 'UNKNOWN'
GROUP BY p.product_id, p.title, p.category
ORDER BY revenue DESC, p.product_id
LIMIT 5;
