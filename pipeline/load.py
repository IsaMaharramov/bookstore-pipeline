from psycopg import sql
from psycopg.types.json import Jsonb

UPSERT_CUSTOMER = """
    INSERT INTO dim_customer (customer_id, full_name, city, signup_date, email)
    VALUES (%(customer_id)s, %(full_name)s, %(city)s, %(signup_date)s, %(email)s)
    ON CONFLICT (customer_id) DO UPDATE SET
        full_name = EXCLUDED.full_name,
        city = EXCLUDED.city,
        signup_date = EXCLUDED.signup_date,
        email = EXCLUDED.email
"""

UPSERT_PRODUCT = """
    INSERT INTO dim_product (product_id, title, category, list_price)
    VALUES (%(product_id)s, %(title)s, %(category)s, %(list_price)s)
    ON CONFLICT (product_id) DO UPDATE SET
        title = EXCLUDED.title,
        category = EXCLUDED.category,
        list_price = COALESCE(EXCLUDED.list_price, dim_product.list_price)
"""

INSERT_DATE = """
    INSERT INTO dim_date (date_key, full_date, year, month, month_name, day_of_week)
    VALUES (%(date_key)s, %(full_date)s, %(year)s, %(month)s, %(month_name)s, %(day_of_week)s)
    ON CONFLICT (date_key) DO NOTHING
"""

UPSERT_ORDER = """
    INSERT INTO fact_orders (order_id, customer_id, product_id, date_key, order_ts, status, quantity, unit_price)
    VALUES (%(order_id)s, %(customer_id)s, %(product_id)s, %(date_key)s, %(order_ts)s, %(status)s, %(quantity)s, %(unit_price)s)
    ON CONFLICT (order_id) DO UPDATE SET
        status = EXCLUDED.status
    WHERE fact_orders.status = 'completed' AND EXCLUDED.status <> fact_orders.status
"""

INSERT_REJECTED = """
    INSERT INTO rejected_orders (order_id, source_file, reason, raw_row)
    VALUES (%(order_id)s, %(source_file)s, %(reason)s, %(raw_row)s)
    ON CONFLICT (order_id, source_file, reason) DO NOTHING
"""

INSERT_LOAD_LOG = """
    INSERT INTO load_log (source_file, rows_read, inserted, updated, rejected)
    VALUES (%(source_file)s, %(rows_read)s, %(inserted)s, %(updated)s, %(rejected)s)
"""


def execute_many(conn, statement, rows):
    with conn.cursor() as cur:
        cur.executemany(statement, rows)
        return cur.rowcount


def upsert_customers(conn, customers):
    execute_many(conn, UPSERT_CUSTOMER, customers)


def upsert_products(conn, products):
    execute_many(conn, UPSERT_PRODUCT, products)


def insert_dates(conn, dates):
    execute_many(conn, INSERT_DATE, dates)


def upsert_orders(conn, orders):
    return execute_many(conn, UPSERT_ORDER, orders)


def insert_rejected(conn, rejected):
    rows = [{**row, "raw_row": Jsonb(row["raw_row"])} for row in rejected]
    execute_many(conn, INSERT_REJECTED, rows)


def insert_load_log(conn, entry):
    conn.execute(INSERT_LOAD_LOG, entry)


def count_rows(conn, table):
    query = sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table))
    return conn.execute(query).fetchone()[0]
