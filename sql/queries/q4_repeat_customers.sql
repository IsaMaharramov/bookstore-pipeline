WITH completed_per_customer AS (
    SELECT customer_id, COUNT(*) AS orders
    FROM fact_orders
    WHERE status = 'completed'
      AND customer_id <> 'UNKNOWN'
    GROUP BY customer_id
),
counts AS (
    SELECT (SELECT COUNT(*) FROM completed_per_customer WHERE orders > 1) AS repeat_customers,
           (SELECT COUNT(*) FROM dim_customer WHERE customer_id <> 'UNKNOWN') AS all_customers
)
SELECT repeat_customers,
       all_customers,
       ROUND(100.0 * repeat_customers / NULLIF(all_customers, 0), 2) AS repeat_pct
FROM counts;
