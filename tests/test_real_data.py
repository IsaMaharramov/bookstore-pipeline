from collections import Counter

from pipeline import clean
from pipeline.extract import DATA_DIR, read_csv

MAIN_FILE = "orders_2026_08_10.csv"
NEW_FILE = "orders_2026_11_01.csv"


def load_dimensions(stats):
    customers = clean.clean_customers(read_csv(DATA_DIR / "customers.csv"), stats)
    products = clean.clean_products(read_csv(DATA_DIR / "products.csv"), stats)
    return customers, products


def clean_file(name, customers, products, stats):
    customer_ids = {c["customer_id"] for c in customers}
    product_ids = {p["product_id"] for p in products}
    return clean.clean_orders(read_csv(DATA_DIR / name), name, customer_ids, product_ids, stats)


def test_dimension_counts():
    stats = Counter()
    customers, products = load_dimensions(stats)
    assert len(customers) == 320
    assert stats["customers: duplicate row removed"] == 6
    assert stats["customers: missing email kept as NULL"] == 20
    assert {c["city"] for c in customers} == {"Bakı", "Sumqayıt", "Gəncə", "Şəki", "Lənkəran"}
    assert len(products) == 60
    assert {p["category"] for p in products} == {"Biznes", "Tarix", "Uşaq kitabları", "Texnologiya", "Bədii ədəbiyyat"}


def test_main_order_file_counts():
    stats = Counter()
    customers, products = load_dimensions(stats)
    orders, rejected = clean_file(MAIN_FILE, customers, products, stats)
    assert stats[f"{MAIN_FILE}: rows read"] == 2425
    assert stats[f"{MAIN_FILE}: duplicate row removed"] == 25
    assert len(rejected) == 18
    assert len(orders) == 2382
    assert stats[f"{MAIN_FILE}: empty customer mapped to UNKNOWN"] == 44
    assert stats[f"{MAIN_FILE}: unknown product mapped to UNKNOWN"] == 25


def test_missing_prices_are_filled_from_orders():
    stats = Counter()
    customers, products = load_dimensions(stats)
    orders, _ = clean_file(MAIN_FILE, customers, products, stats)
    clean.fill_missing_prices(products, orders, stats)
    prices = {p["product_id"]: str(p["list_price"]) for p in products}
    assert prices["P001"] == "12.50"
    assert prices["P045"] == "18.00"


def test_new_file_has_new_orders_and_status_changes():
    stats = Counter()
    customers, products = load_dimensions(stats)
    old, _ = clean_file(MAIN_FILE, customers, products, stats)
    new, rejected = clean_file(NEW_FILE, customers, products, stats)
    old_status = {o["order_id"]: o["status"] for o in old}
    assert len(new) == 68
    assert rejected == []
    assert sum(1 for o in new if o["order_id"] not in old_status) == 60
    changed = [o for o in new if o["order_id"] in old_status and old_status[o["order_id"]] != o["status"]]
    assert len(changed) == 8
    assert all(old_status[o["order_id"]] == "completed" and o["status"] == "refunded" for o in changed)
