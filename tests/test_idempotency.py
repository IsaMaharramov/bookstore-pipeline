from pipeline import run
from pipeline.db import connect
from pipeline.extract import DATA_DIR

NEW_FILE = str(DATA_DIR / "orders_2026_11_01.csv")

SNAPSHOT = """
    SELECT COUNT(*) AS fact_rows,
           SUM(revenue) AS revenue,
           COUNT(*) FILTER (WHERE status = 'refunded') AS refunded,
           (SELECT COUNT(*) FROM dim_customer) AS customers,
           (SELECT COUNT(*) FROM dim_product) AS products,
           (SELECT COUNT(*) FROM dim_date) AS dates,
           (SELECT COUNT(*) FROM rejected_orders) AS rejected
    FROM fact_orders
"""


def snapshot():
    with connect() as conn:
        cur = conn.execute(SNAPSHOT)
        names = [column.name for column in cur.description]
        return dict(zip(names, cur.fetchone()))


def test_main_load_twice_gives_same_state(database):
    run.main([])
    first = snapshot()
    run.main([])
    assert snapshot() == first
    assert first["fact_rows"] == 2382


def test_incremental_load_twice_gives_same_state(database):
    run.main([])
    run.main([NEW_FILE])
    first = snapshot()
    run.main([NEW_FILE])
    assert snapshot() == first
    assert first["fact_rows"] == 2442
    assert first["refunded"] == 199


def test_reloading_old_file_keeps_newer_statuses(database):
    run.main([])
    run.main([NEW_FILE])
    after_incremental = snapshot()
    run.main([])
    assert snapshot() == after_incremental
