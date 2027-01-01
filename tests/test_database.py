from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from pipeline import checks, run
from pipeline.db import connect
from pipeline.extract import DATA_DIR

QUERY_DIR = Path(__file__).resolve().parent.parent / "sql" / "queries"
MAIN_FILE = str(DATA_DIR / "orders_2026_08_10.csv")
NEW_FILE = str(DATA_DIR / "orders_2026_11_01.csv")
BAKU = timezone(timedelta(hours=4))


def fetch(sql):
    with connect() as conn:
        return conn.execute(sql).fetchall()


def scalar(sql):
    return fetch(sql)[0][0]


def run_query(name):
    return fetch((QUERY_DIR / name).read_text(encoding="utf-8"))


def write_order(path, order_ts):
    path.write_text(
        "order_id,order_ts,customer_id,product_id,quantity,unit_price,status\n"
        f"TEST1,{order_ts:%Y-%m-%d %H:%M:%S},C0001,P001,1,12.50,completed\n",
        encoding="utf-8",
    )
    return str(path)


def test_main_load_row_counts(database):
    run.main([])
    assert fetch("SELECT status, COUNT(*) FROM fact_orders GROUP BY status ORDER BY status") == [
        ("cancelled", 253),
        ("completed", 1943),
        ("refunded", 186),
    ]
    assert scalar("SELECT COUNT(*) FROM dim_customer WHERE customer_id <> 'UNKNOWN'") == 320
    assert scalar("SELECT COUNT(*) FROM dim_product WHERE product_id <> 'UNKNOWN'") == 60
    assert scalar("SELECT COUNT(*) FROM fact_orders WHERE customer_id = 'UNKNOWN'") == 44
    assert scalar("SELECT COUNT(*) FROM fact_orders WHERE product_id = 'UNKNOWN'") == 25


def test_rejected_rows_keep_reason_and_raw_row(database):
    run.main([])
    assert fetch("SELECT reason, COUNT(*) FROM rejected_orders GROUP BY reason") == [("non-positive quantity", 18)]
    raw = scalar("SELECT raw_row FROM rejected_orders WHERE order_id = 'O001295'")
    assert raw["quantity"] == "-1"


def test_missing_prices_are_filled(database):
    run.main([])
    assert fetch("SELECT product_id, list_price FROM dim_product WHERE product_id IN ('P001', 'P045') ORDER BY 1") == [
        ("P001", Decimal("12.50")),
        ("P045", Decimal("18.00")),
    ]


def test_checks_find_no_errors_after_load(database):
    run.main([])
    with connect() as conn:
        assert checks.run_checks(conn) == []


def test_failed_error_check_rolls_back_the_whole_load(database, monkeypatch):
    monkeypatch.setattr(checks, "CHECKS", [*checks.CHECKS, ("error", "forced failure", "SELECT 1")])
    with pytest.raises(run.QualityCheckFailed):
        run.main([])
    assert scalar("SELECT to_regclass('public.fact_orders')") is None
    assert scalar("SELECT to_regclass('public.load_log')") is None


def test_order_from_ten_minutes_ago_is_loaded(database, tmp_path):
    ten_minutes_ago = datetime.now(BAKU) - timedelta(minutes=10)
    run.main([write_order(tmp_path / "today.csv", ten_minutes_ago)])
    assert scalar("SELECT COUNT(*) FROM fact_orders") == 1


def test_order_from_tomorrow_is_refused(database, tmp_path):
    tomorrow = datetime.now(BAKU) + timedelta(days=1)
    with pytest.raises(run.QualityCheckFailed, match="orders dated in the future"):
        run.main([write_order(tmp_path / "tomorrow.csv", tomorrow)])


def test_q1_monthly_revenue(database):
    run.main([])
    assert run_query("q1_monthly_revenue.sql") == [
        (2026, 8, "August", Decimal("15466.60"), 654, 808),
        (2026, 9, "September", Decimal("14768.80"), 613, 755),
        (2026, 10, "October", Decimal("15263.60"), 676, 819),
    ]


def test_q2_top5_books(database):
    run.main([])
    assert run_query("q2_top5_books.sql") == [
        ("P038", "Kitab 38", "Tarix", 60, Decimal("2100.00")),
        ("P022", "Kitab 22", "Texnologiya", 48, Decimal("1680.00")),
        ("P007", "Kitab 7", "Biznes", 43, Decimal("1505.00")),
        ("P053", "Kitab 53", "Tarix", 48, Decimal("1435.20")),
        ("P006", "Kitab 6", "Biznes", 46, Decimal("1375.40")),
    ]


def test_q3_city_revenue(database):
    run.main([])
    assert run_query("q3_city_revenue.sql") == [
        ("Bakı", Decimal("25288.40"), 181),
        ("Gəncə", Decimal("7434.40"), 55),
        ("Sumqayıt", Decimal("6885.00"), 51),
        ("Şəki", Decimal("3388.20"), 21),
        ("Lənkəran", Decimal("1636.80"), 11),
        ("Naməlum", Decimal("866.20"), 0),
    ]


def test_q4_repeat_customers(database):
    run.main([])
    assert run_query("q4_repeat_customers.sql") == [(315, 320, Decimal("98.44"))]


def test_q5_top_book_per_category(database):
    run.main([])
    assert run_query("q5_top_book_per_category.sql") == [
        ("Bədii ədəbiyyat", "P029", "Kitab 29", Decimal("1232.00")),
        ("Biznes", "P007", "Kitab 7", Decimal("1505.00")),
        ("Tarix", "P038", "Kitab 38", Decimal("2100.00")),
        ("Texnologiya", "P022", "Kitab 22", Decimal("1680.00")),
        ("Uşaq kitabları", "P003", "Kitab 3", Decimal("1144.00")),
    ]


def test_incremental_load_adds_november_and_applies_refunds(database):
    run.main([])
    run.main([NEW_FILE])
    assert run_query("q1_monthly_revenue.sql") == [
        (2026, 8, "August", Decimal("15429.60"), 652, 808),
        (2026, 9, "September", Decimal("14720.30"), 610, 755),
        (2026, 10, "October", Decimal("15212.60"), 673, 819),
        (2026, 11, "November", Decimal("941.10"), 50, 60),
    ]


def test_load_log_records_each_file_per_run(database):
    run.main([])
    run.main([NEW_FILE])
    run.main([NEW_FILE])
    run.main([])
    assert fetch("SELECT source_file, rows_read, inserted, updated, rejected FROM load_log ORDER BY load_id") == [
        ("orders_2026_08_10.csv", 2425, 2382, 0, 18),
        ("orders_2026_11_01.csv", 68, 60, 8, 0),
        ("orders_2026_11_01.csv", 68, 0, 0, 0),
        ("orders_2026_08_10.csv", 2425, 0, 0, 18),
    ]


def test_load_log_two_files_in_one_run_share_the_load_time(database):
    run.main([MAIN_FILE, NEW_FILE])
    assert fetch("SELECT source_file, inserted, updated FROM load_log ORDER BY load_id") == [
        ("orders_2026_08_10.csv", 2382, 0),
        ("orders_2026_11_01.csv", 60, 8),
    ]
    assert scalar("SELECT COUNT(DISTINCT loaded_at) FROM load_log") == 1
