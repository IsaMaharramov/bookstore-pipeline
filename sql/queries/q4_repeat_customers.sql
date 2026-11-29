WITH completed_per_customer AS (
    SELECT customer_id, COUNT(*) AS orders
    FROM fact_orders
    WHERE status = 'completed'
      AND customer_id <> 'UNKNOWN'
    GROUP BY customer_id
),
all_customers AS (
    SELECT COUNT(*) AS total
    FROM dim_customer
    WHERE customer_id <> 'UNKNOWN'
)
SELECT COUNT(*) FILTER (WHERE c.orders > 1) AS repeat_customers,
       a.total AS all_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE c.orders > 1) / a.total, 2) AS repeat_pct
FROM completed_per_customer AS c
CROSS JOIN all_customers AS a
GROUP BY a.total;
