# Bookstore sales pipeline

[![tests](https://github.com/IsaMaharramov/bookstore-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/IsaMaharramov/bookstore-pipeline/actions/workflows/tests.yml)

A small, repeatable pipeline for an online bookstore. It reads the CSV exports, cleans them, and loads them into a PostgreSQL star schema. It then answers the monthly management questions with SQL.

## How to run

### With Docker (one command)

```
docker compose up --build
```

This starts PostgreSQL, runs the main load (`customers.csv`, `products.csv`, `orders_2026_08_10.csv`) and the data-quality checks, then prints the five SQL results. The `pipeline` container exits when it is done while the database keeps running; press Ctrl+C to stop it. Running it again gives the same database state.

Incremental load of the 1 November file:

```
docker compose run --rm pipeline python -m pipeline.run data/orders_2026_11_01.csv
docker compose run --rm pipeline python -m pipeline.report
```

Start again from an empty database:

```
docker compose down -v
```

### Locally

Requires Python 3.11+ and a PostgreSQL database. The compose file exposes one on `localhost:5433`.

```
docker compose up -d db
python -m pip install -r requirements.txt
python -m pipeline.run
python -m pipeline.run data/orders_2026_11_01.csv
python -m pipeline.report
```

The connection string defaults to `postgresql://bookstore:bookstore@localhost:5433/bookstore`. Set `DATABASE_URL` to use another database (see `.env.example`).

### Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest
```

- `tests/test_clean.py`: one or more tests per cleaning rule. No database needed.
- `tests/test_real_data.py`: the row counts quoted below, computed from the real files. No database needed.
- `tests/test_idempotency.py` and `tests/test_database.py`: integration tests. `tests/conftest.py` starts a throwaway PostgreSQL 16 container with Testcontainers. The tests run the real pipeline against it and check row counts, the five SQL results, idempotency, the incremental load, the load log, and the rollback on a failed check. Each test starts from empty tables, and the container is removed when the run finishes. These tests need Docker. Without it they are skipped locally and fail in CI.

GitHub Actions (`.github/workflows/tests.yml`) runs the whole test suite and the `docker compose` flow on every push.

## Project layout

```
pipeline/
  extract.py   read CSV files
  clean.py     all cleaning rules, one small function per rule
  load.py      upserts into PostgreSQL
  checks.py    post-load data-quality checks
  run.py       entry point: clean -> load -> check, in one transaction
  report.py    runs every file in sql/queries and prints the results
sql/
  schema.sql   star schema
  queries/     q1 ... q5
tests/
  conftest.py  throwaway PostgreSQL container for the integration tests
data/          source CSV files
.github/workflows/tests.yml   runs the tests and the docker compose flow on every push
```

## How a run works

1. `run.py` reads `customers.csv` and `products.csv` and cleans them. It then cleans each order file given on the command line (default: `orders_2026_08_10.csv`).
2. Rows that cannot be valid are collected as rejected rows with a reason. Everything else becomes a clean record.
3. In one database transaction it creates the schema if needed and upserts the dimensions, dates, orders and rejected rows. For each order file it writes one row to `load_log`. It then runs the data-quality checks.
4. If an error-level check fails, the transaction is rolled back and nothing is written. Warnings are printed but do not stop the load.

## Data problems and decisions

All counts come from the supplied files. `tests/test_real_data.py` asserts them.

### customers.csv (326 rows)

| Problem | Evidence | Decision |
|---|---|---|
| Duplicate customer IDs | 6 IDs appear twice (C0038, C0100, C0207, C0266, C0285, C0291). The two rows differ only in name case (`ELNUR BABAYEVA` vs `Elnur Babayeva`). | Keep one row per ID and title-case names written in capitals. 326 rows become 320 customers. If two rows with the same ID ever differ in anything else, the run stops instead of guessing. |
| City written 15 ways | `Bakı`, ` Bakı`, `Baki`, `BAKU`, `baku `, `Sumqayit`, `SUMGAIT`, `Gence`, `GANJA`, `Sheki`, `Lenkeran`, ...; 75 values have leading or trailing spaces. | Trim, lowercase and map to 5 cities (Bakı, Sumqayıt, Gəncə, Şəki, Lənkəran) with an explicit dictionary. An unknown spelling stops the run, so a new city cannot silently appear as a separate group. |
| Three date formats | `2024-07-04` (180), `19.06.2025` (77), `14/03/2025` (69). | Parse all three. Slash and dot dates are day-first: 39 slash dates and 53 dot dates have a first number above 12, and none has a second number above 12. |
| Missing email | 20 customers. | Store NULL. A missing email does not make the customer or their orders less real. |

### products.csv (60 rows)

| Problem | Evidence | Decision |
|---|---|---|
| Price in four formats | `6.00`, `25,00`, `22 AZN`, `12.5 AZN`. | Remove `AZN`, use a dot as the decimal separator, store as `NUMERIC(10,2)`. |
| Missing price | P001 and P045. | Fill from orders: P001 always sold at 12.50 and P045 always at 18.00. A price is filled only when every order of the product has the same price. Revenue never uses this column; it uses the price on the order. |
| Category spelled many ways | `biznes ` / `Biznes`, `TARIX` / `Tarix`, `usaq kitablari` / `Uşaq kitabları`, `texnologiya` / `Texnologiya`, `BƏDİİ` / `bədii ədəbiyyat`. | Map to 5 categories with a dictionary. |
| `IT` as a category | 5 books. | Merged into Texnologiya. Every other variant in the file is a different spelling of the same category, and a 60-book shop is unlikely to split IT from technology. If IT were kept separate, Q5 would get one more row (P043, 800.00). |
| Lowercasing `İ` | In Python, `"BƏDİİ".lower()` returns `"bədi̇i̇"`: the dotted capital I becomes `i` plus a combining dot, so it does not match `"bədii"`. | Replace `İ` with `i` before lowercasing (`normalize_key` in `clean.py`). Covered by a test. |

### orders_2026_08_10.csv (2,425 rows)

| Problem | Evidence | Decision |
|---|---|---|
| Exact duplicate rows | 25 rows are identical copies. No order ID appears with different contents. | Drop the copies. 2,400 unique orders remain. A duplicate ID with different contents would stop the run. |
| Three timestamp formats | `2026-10-28T03:29:40` (865), `2026-09-06 17:19:32` (799), `05.10.2026 22:15` (761, no seconds). | Parse all three. The dot format is day-first: 480 of these timestamps have a first number above 12 and none has a second number above 12. All results fall between 1 August and 31 October 2026. The files have no time zone, so timestamps are stored as the shop's local time (`TIMESTAMP` without time zone). |
| Status in mixed case | `completed`, `Completed`, `COMPLETED`, `cancelled`, `refunded`. | Lowercase and trim. Only these three values are allowed, also enforced by a CHECK constraint. |
| Negative quantity | 18 orders (-1 to -4). 11 of them are marked completed. | Rejected into `rejected_orders` with the reason and the raw row. They are not returns, because returns have their own `refunded` status, and a completed order of minus one book is impossible. Taking the absolute value would be a guess. |
| Empty customer ID | 44 orders. | Kept and linked to an `UNKNOWN` customer. The sale happened and the money is real, so dropping it would understate revenue. It appears as `Naməlum` in the city report. |
| Unknown product | 25 orders for `P999`, which is not in the catalog (27 rows before removing one duplicate and one negative quantity). | Kept and linked to an `UNKNOWN` product, for the same reason. It is excluded from the book rankings (Q2, Q5) but counted in monthly and city revenue. |

Checked and found clean:

- All four files are UTF-8 without a byte order mark, and every line has the expected number of fields.
- Order prices always equal the catalog price.
- No signup date is after the customer's first order, and every customer has at least one order.
- After removing the copies, order IDs run from O000001 to O002400 with no gaps, so no orders are missing from the file.
- Valid quantities are 1 to 4, with no outliers.
- 99 names belong to more than one customer ID, 25 of them even in the same city. Their emails and signup dates are all different, so they are different people with common names, not duplicates. Emails are unique.

Row reconciliation for the main file: 2,425 rows read − 25 duplicates − 18 rejected = 2,382 rows in `fact_orders` (1,943 completed, 253 cancelled, 186 refunded).

### Safeguards for future files

These rules change no row in the supplied files. They exist so that a new monthly file cannot load bad data silently:

- An unknown city or category spelling stops the run and shows the value, so the dictionary is extended on purpose.
- A date, timestamp or price in a format that cannot be read stops the run for customers and products. In orders, the row is rejected as an unparseable value.
- Orders with a missing or negative unit price, or with a status other than completed, cancelled or refunded, are rejected with that reason.
- A customer or product ID that is not empty but is missing from the master files is mapped to `UNKNOWN`, like the empty ones.
- Two rows with the same customer, product or order ID but different contents stop the run instead of one being picked silently.
- Emails are trimmed and lowercased, and repeated spaces in names and titles are collapsed.

## Data model

Star schema in `sql/schema.sql`:

```mermaid
erDiagram
    dim_customer ||--o{ fact_orders : "places"
    dim_product ||--o{ fact_orders : "is sold in"
    dim_date ||--o{ fact_orders : "is the day of"

    fact_orders {
        text order_id PK
        text customer_id FK
        text product_id FK
        integer date_key FK
        timestamp order_ts
        text status "completed, cancelled or refunded"
        integer quantity "greater than 0"
        numeric unit_price "price paid, 0 or more"
        numeric revenue "generated: quantity * unit_price"
    }
    dim_customer {
        text customer_id PK
        text full_name
        text city
        date signup_date
        text email
    }
    dim_product {
        text product_id PK
        text title
        text category
        numeric list_price
    }
    dim_date {
        integer date_key PK "YYYYMMDD"
        date full_date UK
        smallint year
        smallint month
        text month_name
        smallint day_of_week
    }
    rejected_orders {
        text order_id PK
        text source_file PK
        text reason PK
        jsonb raw_row "source row as read"
    }
    load_log {
        integer load_id PK
        text source_file
        timestamptz loaded_at
        integer rows_read
        integer inserted
        integer updated
        integer rejected
    }
```

`rejected_orders` and `load_log` stand apart on purpose. They record what happened during loading, not sales, so they have no foreign keys to the dimensions.

| Table | Grain | Key |
|---|---|---|
| `fact_orders` | one row per order; every order in the data has exactly one product | `order_id` |
| `dim_customer` | one row per customer | `customer_id` |
| `dim_product` | one row per book | `product_id` |
| `dim_date` | one row per calendar day that has orders | `date_key` (YYYYMMDD) |
| `rejected_orders` | one row per rejected source row and reason | `order_id, source_file, reason` |
| `load_log` | one row per order file per run | `load_id` |

Reasons for this design:

- The source files are already split into customers, products and orders (third normal form). The warehouse keeps that split as a star, with the measures in one narrow fact table and descriptive attributes in the dimensions. Category stays a column of `dim_product` instead of a separate table. With 5 categories and one writer that standardises the spelling, an extra join would add nothing.
- `unit_price` is stored on the order, not looked up from the product. It is the price paid at the time of sale, so revenue stays correct if the catalog price changes later.
- `UNKNOWN` rows in `dim_customer` and `dim_product` let incomplete orders keep their revenue. Every fact row still joins to its dimensions with an inner join.
- `revenue` is a generated column (`quantity * unit_price`), so every query uses the same definition.
- CHECK constraints reject non-positive quantities, negative prices and unknown statuses at the database level, even if a future code change lets them through.
- Money uses `NUMERIC`, never floating point.
- `dim_date` makes the monthly report a simple join and gives readable month names.

### Normal forms

I checked the source files against the normal forms before choosing the model:

- 1NF: every value is atomic and there are no repeating groups. Each order has one product, and no cell holds a list. The raw files break 1NF in one way: because of the duplicate rows, `customer_id` and `order_id` are not unique. Removing the copies and declaring primary keys fixes this.
- 2NF: each file has a single-column key, so no column can depend on only part of a key.
- 3NF: no non-key column depends on another non-key column. City and category have no attributes of their own, so they stay plain columns instead of separate tables. In the supplied orders `unit_price` always equals the catalog price, which looks like `product_id → unit_price`. It stays on the order because it is the price at the time of sale and stops matching once the catalog changes.

Where the model leaves 3NF on purpose:

- In `dim_date`, `month_name` depends on `month`, which is not a key. This is the usual trade in a star schema: dates never change, so the repetition cannot go out of sync, and reports need no extra join or date formatting.
- `revenue` follows from `quantity * unit_price`. It is a generated column, so it cannot disagree with its inputs.
- `rejected_orders` is a log, not part of the model. `raw_row` depends on `order_id` and `source_file` but not on `reason`, so a row with two reasons would store its raw data twice. The pipeline gives each rejected row one reason.

## Idempotency and the incremental load

Every write is an upsert on the natural key:

- Dimensions: `ON CONFLICT DO UPDATE`. For products, a missing price never overwrites a known one (`COALESCE`).
- Dates and rejected rows: `ON CONFLICT DO NOTHING`.
- Orders: `ON CONFLICT (order_id) DO UPDATE SET status = EXCLUDED.status WHERE fact_orders.status = 'completed' AND EXCLUDED.status <> fact_orders.status`. A row is only rewritten when its status really changes.

Running the same file twice therefore leaves the data unchanged. The only table that grows is `load_log`, which records every load by design.

`orders_2026_11_01.csv` has 68 rows: 60 new orders from 1 November and 8 earlier orders that changed from completed to refunded. Loading it inserts 60 rows (2,382 → 2,442) and updates the 8 statuses. Loading it again changes nothing.

The new file has the same problems as the main one (three timestamp formats, status in mixed case, one empty customer ID) and goes through the same cleaning. The 8 changed orders differ from the earlier file only in status. Their timestamps, quantities and prices are identical, which is why status is the only column the upsert updates.

The `WHERE fact_orders.status = 'completed'` guard treats cancelled and refunded as final states. If the older August–October file is loaded again after the November file, the refunds are not reverted to completed. `tests/test_idempotency.py` covers all three cases.

### Load log

Every run writes one row per order file to `load_log`, in the same transaction as the load. After the main load, the November file, and the November file again:

| load_id | source_file | rows_read | inserted | updated | rejected |
|---|---|---|---|---|---|
| 1 | orders_2026_08_10.csv | 2425 | 2382 | 0 | 18 |
| 2 | orders_2026_11_01.csv | 68 | 60 | 8 | 0 |
| 3 | orders_2026_11_01.csv | 68 | 0 | 0 | 0 |

- `inserted` is the growth of `fact_orders` while the file loads. `updated` is the number of rows the upsert changed (from the cursor's row count) minus the inserted ones.
- The third row shows idempotency from inside the database: the same file again inserts and updates nothing.
- `rejected` counts the file's rejected rows on every run, because the file still contains them.
- `loaded_at` is the transaction time, so files loaded in one run share it. It is a `TIMESTAMPTZ`, because it records when the server did the work, unlike `order_ts`, which is the shop's local time.
- A load that fails a check is rolled back together with its log row, so the log lists only loads that really happened.

## Data-quality checks

`pipeline/checks.py` runs after every load, inside the same transaction.

| Level | Check | Main load result |
|---|---|---|
| error | non-positive quantity | 0 |
| error | negative unit price | 0 |
| error | unknown status | 0 |
| error | order dated in the future | 0 |
| error | `date_key` does not match `order_ts` | 0 |
| error | order pointing to a missing customer or product | 0 |
| warning | orders with an empty or unknown customer | 44 |
| warning | orders with an unknown product | 25 |
| warning | products without a price | 0 |
| warning | rejected order rows | 18 |

An error rolls the whole load back. Warnings report the known gaps described above.

## Revenue rule

Revenue is `SUM(quantity * unit_price)` over orders with status `completed`.

- A cancelled order was never paid.
- A refunded order was paid and the money was returned, so it contributes nothing.

The data has no refund date, so a refund cannot be placed in the month it happened. Excluding refunded orders from the month of sale is the most accurate option. For reference, the main load contains 45,499.00 AZN completed, 5,865.40 cancelled and 4,544.20 refunded.

Order counts in Q1 are shown both ways: completed orders and all orders placed.

## SQL results

Each query is in `sql/queries/`. The results below are for the main load (`python -m pipeline.run`, before the 1 November file). `python -m pipeline.report` prints them.

### Q1. Revenue and number of orders per month

| year | month | month_name | revenue | completed_orders | orders_placed |
|---|---|---|---|---|---|
| 2026 | 8 | August | 15466.60 | 654 | 808 |
| 2026 | 9 | September | 14768.80 | 613 | 755 |
| 2026 | 10 | October | 15263.60 | 676 | 819 |

### Q2. Top 5 books by revenue

| product_id | title | category | units_sold | revenue |
|---|---|---|---|---|
| P038 | Kitab 38 | Tarix | 60 | 2100.00 |
| P022 | Kitab 22 | Texnologiya | 48 | 1680.00 |
| P007 | Kitab 7 | Biznes | 43 | 1505.00 |
| P053 | Kitab 53 | Tarix | 48 | 1435.20 |
| P006 | Kitab 6 | Biznes | 46 | 1375.40 |

P008 sold more units (51) but earned less (1,275.00). Ranking by revenue and ranking by units give different answers.

### Q3. Revenue and number of customers per city

| city | revenue | customers |
|---|---|---|
| Bakı | 25288.40 | 181 |
| Gəncə | 7434.40 | 55 |
| Sumqayıt | 6885.00 | 51 |
| Şəki | 3388.20 | 21 |
| Lənkəran | 1636.80 | 11 |
| Naməlum | 866.20 | 0 |

`customers` counts distinct customers with at least one completed order. Bakı has 182 registered customers, 181 of whom have a completed order. `Naməlum` is the revenue from orders without a customer ID. It counts as 0 customers because it is not one person.

### Q4. Share of customers with more than one order

| repeat_customers | all_customers | repeat_pct |
|---|---|---|
| 315 | 320 | 98.44 |

This uses completed orders and all registered customers as the denominator, and excludes the `UNKNOWN` customer.

- Counting orders of any status: 318 of 320 (99.38%).
- Using only customers who bought as the denominator: 315 of 319 (98.75%).

The share is high because there are 1,907 completed orders with a known customer for 320 customers, about 6 per customer on average.

### Q5. Top book per category by revenue (window function)

| category | product_id | title | revenue |
|---|---|---|---|
| Bədii ədəbiyyat | P029 | Kitab 29 | 1232.00 |
| Biznes | P007 | Kitab 7 | 1505.00 |
| Tarix | P038 | Kitab 38 | 2100.00 |
| Texnologiya | P022 | Kitab 22 | 1680.00 |
| Uşaq kitabları | P003 | Kitab 3 | 1144.00 |

The query uses `RANK()`, not `ROW_NUMBER()`, so if two books tie for first place, both are shown. There are no ties in this data.

### After the incremental load

Q1 after loading `orders_2026_11_01.csv`. The 8 refunds lower August–October, and November appears:

| year | month | month_name | revenue | completed_orders | orders_placed |
|---|---|---|---|---|---|
| 2026 | 8 | August | 15429.60 | 652 | 808 |
| 2026 | 9 | September | 14720.30 | 610 | 755 |
| 2026 | 10 | October | 15212.60 | 673 | 819 |
| 2026 | 11 | November | 941.10 | 50 | 60 |

## What I would do with more time

- Keep the history of customer attributes (slowly changing dimension type 2), so an order stays in the city where the customer lived at the time.
- Send unknown cities and categories to a quarantine table and alert, instead of stopping the run.
- Use a source `updated_at` field, if the shop can provide one, to decide which status is newer instead of relying on the status order.
- Store a hash of each file in `load_log` and skip files that were already loaded. Also log failed runs, in a separate transaction, so they leave a trace too.
- Manage schema changes with migration files, for example with Alembic. `CREATE TABLE IF NOT EXISTS` does not change a table that already exists, so a new column added to `schema.sql` would not reach a database created earlier.
- Move the SQL transformations into dbt with tests, and schedule the pipeline with an orchestrator such as Airflow.

---

Time spent: about 6 hours.

AI tools: I worked with Claude as a pair programmer. I reviewed, tested and changed its output, wrote some parts myself, and can explain and edit any part of the code.
