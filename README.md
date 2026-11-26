# Bookstore sales pipeline

Python pipeline that cleans the bookstore CSV exports and loads them into a PostgreSQL star schema for monthly reporting.

## How to run

Requirements: Python 3.11+, Docker.

```
docker compose up -d db
python -m pip install -r requirements.txt
python -m pipeline.run
```

The database listens on `localhost:5433` (user, password and database are all `bookstore`). Set `DATABASE_URL` to use another database; see `.env.example`.

## Data model

Star schema in `sql/schema.sql`:

| Table | Grain | Key |
|---|---|---|
| `fact_orders` | one row per order (every order has exactly one product) | `order_id` |
| `dim_customer` | one row per customer | `customer_id` |
| `dim_product` | one row per book | `product_id` |
| `dim_date` | one row per calendar day | `date_key` (YYYYMMDD) |

`dim_customer` and `dim_product` each contain an `UNKNOWN` row. Orders with an empty customer or a product that is not in the catalog point to it, so the sale is still counted and every fact row joins to its dimensions.

`revenue` is a generated column (`quantity * unit_price`), so every query uses the same definition. CHECK constraints reject non-positive quantities and unknown statuses at the database level.
