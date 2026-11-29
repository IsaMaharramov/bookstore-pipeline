import sys
from collections import Counter
from pathlib import Path

from pipeline import checks, clean, load
from pipeline.db import connect, create_schema
from pipeline.extract import DATA_DIR, read_csv

DEFAULT_ORDER_FILES = [DATA_DIR / "orders_2026_08_10.csv"]


class QualityCheckFailed(Exception):
    pass


def main(argv):
    order_files = [Path(arg) for arg in argv] or DEFAULT_ORDER_FILES
    stats = Counter()

    customers = clean.clean_customers(read_csv(DATA_DIR / "customers.csv"), stats)
    products = clean.clean_products(read_csv(DATA_DIR / "products.csv"), stats)
    customer_ids = {c["customer_id"] for c in customers}
    product_ids = {p["product_id"] for p in products}

    batches = []
    for path in order_files:
        rows = read_csv(path)
        file_orders, file_rejected = clean.clean_orders(rows, path.name, customer_ids, product_ids, stats)
        batches.append({"source_file": path.name, "rows_read": len(rows), "orders": file_orders, "rejected": file_rejected})
    orders = [order for batch in batches for order in batch["orders"]]

    clean.fill_missing_prices(products, orders, stats)
    dates = clean.build_dates(orders)

    with connect() as conn:
        create_schema(conn)
        before = load.count_rows(conn, "fact_orders")
        load.upsert_customers(conn, customers)
        load.upsert_products(conn, products)
        load.insert_dates(conn, dates)
        log = [load_order_file(conn, batch) for batch in batches]
        after = load.count_rows(conn, "fact_orders")

        print("Data quality checks:")
        failures = checks.run_checks(conn)
        if failures:
            raise QualityCheckFailed(", ".join(failures))

    print("Cleaning summary:")
    for key, value in sorted(stats.items()):
        print(f"  {key}: {value}")
    print(f"Loaded {len(customers)} customers, {len(products)} products, {len(orders)} orders")
    for entry in log:
        print(f"{entry['source_file']}: {entry['rows_read']} rows read, {entry['inserted']} inserted, "
              f"{entry['updated']} updated, {entry['rejected']} rejected")
    print(f"fact_orders: {before} -> {after} rows")
    return 0


def load_order_file(conn, batch):
    before = load.count_rows(conn, "fact_orders")
    changed = load.upsert_orders(conn, batch["orders"])
    inserted = load.count_rows(conn, "fact_orders") - before
    load.insert_rejected(conn, batch["rejected"])
    entry = {
        "source_file": batch["source_file"],
        "rows_read": batch["rows_read"],
        "inserted": inserted,
        "updated": changed - inserted,
        "rejected": len(batch["rejected"]),
    }
    load.insert_load_log(conn, entry)
    return entry


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except QualityCheckFailed as error:
        print(f"Load rolled back, failed checks: {error}")
        sys.exit(1)
