CHECKS = [
    ("error", "orders with non-positive quantity", "SELECT COUNT(*) FROM fact_orders WHERE quantity <= 0"),
    ("error", "orders with negative unit price", "SELECT COUNT(*) FROM fact_orders WHERE unit_price < 0"),
    (
        "error",
        "orders with an unknown status",
        "SELECT COUNT(*) FROM fact_orders WHERE status NOT IN ('completed', 'cancelled', 'refunded')",
    ),
    ("error", "orders dated in the future", "SELECT COUNT(*) FROM fact_orders WHERE order_ts > now() AT TIME ZONE 'Asia/Baku'"),
    (
        "error",
        "orders whose date_key does not match order_ts",
        "SELECT COUNT(*) FROM fact_orders WHERE date_key <> to_char(order_ts, 'YYYYMMDD')::INTEGER",
    ),
    (
        "error",
        "orders pointing to a missing customer or product",
        """
        SELECT COUNT(*)
        FROM fact_orders AS f
        LEFT JOIN dim_customer AS c ON c.customer_id = f.customer_id
        LEFT JOIN dim_product AS p ON p.product_id = f.product_id
        WHERE c.customer_id IS NULL OR p.product_id IS NULL
        """,
    ),
    ("warning", "orders with an empty or unknown customer", "SELECT COUNT(*) FROM fact_orders WHERE customer_id = 'UNKNOWN'"),
    ("warning", "orders with an unknown product", "SELECT COUNT(*) FROM fact_orders WHERE product_id = 'UNKNOWN'"),
    (
        "warning",
        "products without a price",
        "SELECT COUNT(*) FROM dim_product WHERE list_price IS NULL AND product_id <> 'UNKNOWN'",
    ),
    ("warning", "rejected order rows", "SELECT COUNT(*) FROM rejected_orders"),
]


def run_checks(conn):
    failures = []
    for level, name, sql in CHECKS:
        count = conn.execute(sql).fetchone()[0]
        label = "ok" if count == 0 else level
        print(f"  [{label:>7}] {name}: {count}")
        if level == "error" and count:
            failures.append(name)
    return failures
