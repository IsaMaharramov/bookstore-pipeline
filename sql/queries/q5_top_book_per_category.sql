WITH book_revenue AS (
    SELECT p.category,
           p.product_id,
           p.title,
           SUM(f.revenue) AS revenue
    FROM fact_orders AS f
    JOIN dim_product AS p ON p.product_id = f.product_id
    WHERE f.status = 'completed'
      AND p.product_id <> 'UNKNOWN'
    GROUP BY p.category, p.product_id, p.title
),
ranked AS (
    SELECT category,
           product_id,
           title,
           revenue,
           RANK() OVER (PARTITION BY category ORDER BY revenue DESC) AS revenue_rank
    FROM book_revenue
)
SELECT category, product_id, title, revenue
FROM ranked
WHERE revenue_rank = 1
ORDER BY category;
