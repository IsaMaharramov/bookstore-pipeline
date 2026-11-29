import psycopg
import pytest

from pipeline import run
from pipeline.db import connect
from pipeline.extract import DATA_DIR

NEW_FILE = str(DATA_DIR / "orders_2026_11_01.csv")

SNAPSHOT = """
    SELECT COUNT(*),
           SUM(revenue),
           COUNT(*) FILTER (WHERE status = 'refunded'),
           (SELECT COUNT(*) FROM dim_customer),
           (SELECT COUNT(*) FROM dim_product),
           (SELECT COUNT(*) FROM rejected_orders)
    FROM fact_orders
"""


def snapshot():
    with connect() as conn:
        return conn.execute(SNAPSHOT).fetchone()


@pytest.fixture
def database():
    try:
        connect().close()
    except psycopg.OperationalError:
        pytest.skip("database is not reachable")


def test_main_load_twice_gives_same_state(database):
    run.main([])
    first = snapshot()
    run.main([])
    assert snapshot() == first


def test_incremental_load_twice_gives_same_state(database):
    run.main([NEW_FILE])
    first = snapshot()
    run.main([NEW_FILE])
    assert snapshot() == first


def test_reloading_old_file_keeps_newer_statuses(database):
    run.main([NEW_FILE])
    after_incremental = snapshot()
    run.main([])
    assert snapshot() == after_incremental
