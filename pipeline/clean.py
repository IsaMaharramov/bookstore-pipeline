from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

UNKNOWN = "UNKNOWN"

CITY_MAP = {
    "bakı": "Bakı",
    "baki": "Bakı",
    "baku": "Bakı",
    "sumqayıt": "Sumqayıt",
    "sumqayit": "Sumqayıt",
    "sumgait": "Sumqayıt",
    "gəncə": "Gəncə",
    "gence": "Gəncə",
    "ganja": "Gəncə",
    "şəki": "Şəki",
    "sheki": "Şəki",
    "lənkəran": "Lənkəran",
    "lenkeran": "Lənkəran",
}

CATEGORY_MAP = {
    "biznes": "Biznes",
    "tarix": "Tarix",
    "uşaq kitabları": "Uşaq kitabları",
    "usaq kitablari": "Uşaq kitabları",
    "texnologiya": "Texnologiya",
    "it": "Texnologiya",
    "bədii ədəbiyyat": "Bədii ədəbiyyat",
    "bədii": "Bədii ədəbiyyat",
}

STATUSES = {"completed", "cancelled", "refunded"}

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y")
TIMESTAMP_FORMATS = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M")

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def normalize_key(text):
    return " ".join(text.replace("İ", "i").lower().split())


def map_value(raw, mapping, field):
    key = normalize_key(raw)
    if key not in mapping:
        raise ValueError(f"unknown {field}: {raw!r}")
    return mapping[key]


def parse_with_formats(raw, formats):
    text = raw.strip()
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {raw!r}")


def parse_date(raw):
    return parse_with_formats(raw, DATE_FORMATS).date()


def parse_timestamp(raw):
    return parse_with_formats(raw, TIMESTAMP_FORMATS)


def parse_price(raw):
    text = raw.replace("AZN", "").strip().replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"invalid price: {raw!r}") from None


def clean_name(raw):
    name = " ".join(raw.split())
    return name.title() if name.isupper() else name


def date_key(day):
    return day.year * 10000 + day.month * 100 + day.day


def clean_customers(rows, stats):
    customers = {}
    for row in rows:
        customer = {
            "customer_id": row["customer_id"].strip(),
            "full_name": clean_name(row["full_name"]),
            "city": map_value(row["city"], CITY_MAP, "city"),
            "signup_date": parse_date(row["signup_date"]),
            "email": row["email"].strip().lower() or None,
        }
        existing = customers.get(customer["customer_id"])
        if existing is None:
            customers[customer["customer_id"]] = customer
            if customer["email"] is None:
                stats["customers: missing email kept as NULL"] += 1
        elif existing == customer:
            stats["customers: duplicate row removed"] += 1
        else:
            raise ValueError(f"conflicting rows for customer {customer['customer_id']}")
    return list(customers.values())


def clean_products(rows, stats):
    products = {}
    for row in rows:
        product = {
            "product_id": row["product_id"].strip(),
            "title": " ".join(row["title"].split()),
            "category": map_value(row["category"], CATEGORY_MAP, "category"),
            "list_price": parse_price(row["price"]),
        }
        existing = products.get(product["product_id"])
        if existing is None:
            products[product["product_id"]] = product
            if product["list_price"] is None:
                stats["products: missing price"] += 1
        elif existing == product:
            stats["products: duplicate row removed"] += 1
        else:
            raise ValueError(f"conflicting rows for product {product['product_id']}")
    return list(products.values())


def order_problem(row):
    try:
        quantity = int(row["quantity"])
        unit_price = parse_price(row["unit_price"])
        parse_timestamp(row["order_ts"])
    except ValueError:
        return "unparseable value"
    if quantity <= 0:
        return "non-positive quantity"
    if unit_price is None or unit_price < 0:
        return "missing or negative unit price"
    if normalize_key(row["status"]) not in STATUSES:
        return "unknown status"
    return None


def resolve_key(raw, known, field, source, stats):
    key = raw.strip()
    if key in known:
        return key
    problem = "empty" if not key else "unknown"
    stats[f"{source}: {problem} {field} mapped to {UNKNOWN}"] += 1
    return UNKNOWN


def build_order(row, customer_ids, product_ids, source, stats):
    order_ts = parse_timestamp(row["order_ts"])
    return {
        "order_id": row["order_id"].strip(),
        "customer_id": resolve_key(row["customer_id"], customer_ids, "customer", source, stats),
        "product_id": resolve_key(row["product_id"], product_ids, "product", source, stats),
        "date_key": date_key(order_ts.date()),
        "order_ts": order_ts,
        "status": normalize_key(row["status"]),
        "quantity": int(row["quantity"]),
        "unit_price": parse_price(row["unit_price"]),
    }


def clean_orders(rows, source, customer_ids, product_ids, stats):
    stats[f"{source}: rows read"] += len(rows)
    seen = {}
    orders = []
    rejected = []
    for row in rows:
        order_id = row["order_id"].strip()
        if order_id in seen:
            if seen[order_id] != row:
                raise ValueError(f"{source}: conflicting rows for order {order_id}")
            stats[f"{source}: duplicate row removed"] += 1
            continue
        seen[order_id] = row
        reason = order_problem(row)
        if reason:
            rejected.append({"order_id": order_id, "source_file": source, "reason": reason, "raw_row": row})
            stats[f"{source}: rejected, {reason}"] += 1
            continue
        orders.append(build_order(row, customer_ids, product_ids, source, stats))
    return orders, rejected


def fill_missing_prices(products, orders, stats):
    prices = defaultdict(set)
    for order in orders:
        prices[order["product_id"]].add(order["unit_price"])
    for product in products:
        seen = prices[product["product_id"]]
        if product["list_price"] is None and len(seen) == 1:
            product["list_price"] = next(iter(seen))
            stats["products: missing price filled from orders"] += 1


def build_dates(orders):
    days = {order["order_ts"].date() for order in orders}
    return [
        {
            "date_key": date_key(day),
            "full_date": day,
            "year": day.year,
            "month": day.month,
            "month_name": MONTH_NAMES[day.month - 1],
            "day_of_week": day.isoweekday(),
        }
        for day in sorted(days)
    ]
