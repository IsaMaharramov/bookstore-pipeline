from collections import Counter
from datetime import date, datetime
from decimal import Decimal

import pytest

from pipeline import clean


def customer_row(**overrides):
    row = {
        "customer_id": "C0100",
        "full_name": "Elnur Babayeva",
        "city": "Baki",
        "signup_date": "31.12.2024",
        "email": "elnur.babayeva100@example.com",
    }
    row.update(overrides)
    return row


def order_row(**overrides):
    row = {
        "order_id": "O000001",
        "order_ts": "2026-08-09T13:14:48",
        "customer_id": "C0001",
        "product_id": "P001",
        "quantity": "1",
        "unit_price": "12.50",
        "status": "completed",
    }
    row.update(overrides)
    return row


def clean_one_file(rows):
    stats = Counter()
    orders, rejected = clean.clean_orders(rows, "test.csv", {"C0001"}, {"P001"}, stats)
    return orders, rejected, stats


@pytest.mark.parametrize("raw", [" Bakı", "Bakı", "Baki", "BAKU", "baku "])
def test_baku_spellings_map_to_one_city(raw):
    assert clean.map_value(raw, clean.CITY_MAP, "city") == "Bakı"


@pytest.mark.parametrize("raw, expected", [("SUMGAIT", "Sumqayıt"), ("GANJA", "Gəncə"), ("Sheki", "Şəki")])
def test_english_city_spellings(raw, expected):
    assert clean.map_value(raw, clean.CITY_MAP, "city") == expected


def test_unknown_city_raises():
    with pytest.raises(ValueError):
        clean.map_value("Mingəçevir", clean.CITY_MAP, "city")


def test_dotted_capital_i_matches_category():
    assert clean.map_value("BƏDİİ", clean.CATEGORY_MAP, "category") == "Bədii ədəbiyyat"


@pytest.mark.parametrize("raw, expected", [("biznes ", "Biznes"), ("TARIX", "Tarix"), ("usaq kitablari", "Uşaq kitabları"), ("IT", "Texnologiya")])
def test_category_variants(raw, expected):
    assert clean.map_value(raw, clean.CATEGORY_MAP, "category") == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("2024-07-04", date(2024, 7, 4)), ("19.06.2025", date(2025, 6, 19)), ("14/03/2025", date(2025, 3, 14))],
)
def test_parse_date_formats(raw, expected):
    assert clean.parse_date(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2026-10-28T03:29:40", datetime(2026, 10, 28, 3, 29, 40)),
        ("2026-09-06 17:19:32", datetime(2026, 9, 6, 17, 19, 32)),
        ("05.10.2026 22:15", datetime(2026, 10, 5, 22, 15)),
    ],
)
def test_parse_timestamp_formats(raw, expected):
    assert clean.parse_timestamp(raw) == expected


def test_unrecognised_date_raises():
    with pytest.raises(ValueError):
        clean.parse_date("2025/03/14")


@pytest.mark.parametrize(
    "raw, expected",
    [("6.00", Decimal("6.00")), ("25,00", Decimal("25.00")), ("22 AZN", Decimal("22.00")), ("12.5 AZN", Decimal("12.50")), ("", None)],
)
def test_parse_price_formats(raw, expected):
    assert clean.parse_price(raw) == expected


def test_invalid_price_raises():
    with pytest.raises(ValueError):
        clean.parse_price("free")


def test_uppercase_name_is_title_cased():
    assert clean.clean_name("FƏRID İBRAHIMOV") == "Fərid İbrahimov"
    assert clean.clean_name("Aysel Kərimov") == "Aysel Kərimov"


def test_duplicate_customer_rows_are_merged():
    stats = Counter()
    customers = clean.clean_customers([customer_row(full_name="ELNUR BABAYEVA"), customer_row()], stats)
    assert len(customers) == 1
    assert customers[0]["full_name"] == "Elnur Babayeva"
    assert customers[0]["city"] == "Bakı"
    assert customers[0]["signup_date"] == date(2024, 12, 31)
    assert stats["customers: duplicate row removed"] == 1


def test_conflicting_customer_rows_raise():
    with pytest.raises(ValueError):
        clean.clean_customers([customer_row(), customer_row(city="Gəncə")], Counter())


def test_empty_email_becomes_null():
    stats = Counter()
    customers = clean.clean_customers([customer_row(email="")], stats)
    assert customers[0]["email"] is None
    assert stats["customers: missing email kept as NULL"] == 1


def test_product_price_and_category_are_cleaned():
    stats = Counter()
    rows = [
        {"product_id": "P003", "title": "Kitab 3", "category": "usaq kitablari", "price": "22 AZN"},
        {"product_id": "P001", "title": "Kitab 1", "category": "biznes ", "price": ""},
    ]
    products = clean.clean_products(rows, stats)
    assert products[0] == {"product_id": "P003", "title": "Kitab 3", "category": "Uşaq kitabları", "list_price": Decimal("22.00")}
    assert products[1]["list_price"] is None
    assert stats["products: missing price"] == 1


def test_duplicate_product_rows_are_merged():
    stats = Counter()
    row = {"product_id": "P002", "title": "Kitab 2", "category": "Biznes", "price": "6.00"}
    products = clean.clean_products([row, dict(row, category="biznes ")], stats)
    assert len(products) == 1
    assert stats["products: duplicate row removed"] == 1


def test_conflicting_product_rows_raise():
    row = {"product_id": "P002", "title": "Kitab 2", "category": "Biznes", "price": "6.00"}
    with pytest.raises(ValueError):
        clean.clean_products([row, dict(row, price="7.00")], Counter())


def test_valid_order_is_cleaned():
    orders, rejected, _ = clean_one_file([order_row(status="COMPLETED", order_ts="09.08.2026 13:14")])
    assert rejected == []
    assert orders[0]["status"] == "completed"
    assert orders[0]["order_ts"] == datetime(2026, 8, 9, 13, 14)
    assert orders[0]["date_key"] == 20260809
    assert orders[0]["unit_price"] == Decimal("12.50")


def test_exact_duplicate_order_is_dropped():
    orders, _, stats = clean_one_file([order_row(), order_row()])
    assert len(orders) == 1
    assert stats["test.csv: duplicate row removed"] == 1


def test_conflicting_duplicate_order_raises():
    with pytest.raises(ValueError):
        clean_one_file([order_row(), order_row(quantity="2")])


def test_negative_quantity_is_rejected():
    orders, rejected, _ = clean_one_file([order_row(quantity="-1")])
    assert orders == []
    assert rejected[0]["reason"] == "non-positive quantity"


def test_unknown_status_is_rejected():
    _, rejected, _ = clean_one_file([order_row(status="shipped")])
    assert rejected[0]["reason"] == "unknown status"


def test_empty_customer_maps_to_unknown():
    orders, _, stats = clean_one_file([order_row(customer_id="")])
    assert orders[0]["customer_id"] == clean.UNKNOWN
    assert stats["test.csv: empty customer mapped to UNKNOWN"] == 1


def test_unknown_product_maps_to_unknown():
    orders, _, stats = clean_one_file([order_row(product_id="P999")])
    assert orders[0]["product_id"] == clean.UNKNOWN
    assert stats["test.csv: unknown product mapped to UNKNOWN"] == 1


def test_missing_price_is_filled_when_orders_agree():
    products = [{"product_id": "P001", "title": "Kitab 1", "category": "Biznes", "list_price": None}]
    orders = [{"product_id": "P001", "unit_price": Decimal("12.50")}] * 3
    stats = Counter()
    clean.fill_missing_prices(products, orders, stats)
    assert products[0]["list_price"] == Decimal("12.50")


def test_missing_price_stays_null_when_orders_disagree():
    products = [{"product_id": "P001", "title": "Kitab 1", "category": "Biznes", "list_price": None}]
    orders = [{"product_id": "P001", "unit_price": Decimal("12.50")}, {"product_id": "P001", "unit_price": Decimal("10.00")}]
    clean.fill_missing_prices(products, orders, Counter())
    assert products[0]["list_price"] is None


def test_build_dates():
    orders = [{"order_ts": datetime(2026, 10, 31, 20, 50)}, {"order_ts": datetime(2026, 10, 31, 9, 0)}]
    assert clean.build_dates(orders) == [
        {"date_key": 20261031, "full_date": date(2026, 10, 31), "year": 2026, "month": 10, "month_name": "October", "day_of_week": 6}
    ]
