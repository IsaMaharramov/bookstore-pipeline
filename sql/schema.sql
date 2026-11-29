CREATE TABLE IF NOT EXISTS dim_customer (
    customer_id  TEXT PRIMARY KEY,
    full_name    TEXT NOT NULL,
    city         TEXT NOT NULL,
    signup_date  DATE,
    email        TEXT
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_id  TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    category    TEXT NOT NULL,
    list_price  NUMERIC(10, 2)
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key     INTEGER PRIMARY KEY,
    full_date    DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    month_name   TEXT NOT NULL,
    day_of_week  SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id     TEXT PRIMARY KEY,
    customer_id  TEXT NOT NULL REFERENCES dim_customer (customer_id),
    product_id   TEXT NOT NULL REFERENCES dim_product (product_id),
    date_key     INTEGER NOT NULL REFERENCES dim_date (date_key),
    order_ts     TIMESTAMP NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('completed', 'cancelled', 'refunded')),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    revenue      NUMERIC(12, 2) GENERATED ALWAYS AS (quantity * unit_price) STORED
);

CREATE TABLE IF NOT EXISTS rejected_orders (
    order_id     TEXT NOT NULL,
    source_file  TEXT NOT NULL,
    reason       TEXT NOT NULL,
    raw_row      JSONB NOT NULL,
    PRIMARY KEY (order_id, source_file, reason)
);

CREATE TABLE IF NOT EXISTS load_log (
    load_id      INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_file  TEXT NOT NULL,
    loaded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    rows_read    INTEGER NOT NULL,
    inserted     INTEGER NOT NULL,
    updated      INTEGER NOT NULL,
    rejected     INTEGER NOT NULL
);

INSERT INTO dim_customer (customer_id, full_name, city, signup_date, email)
VALUES ('UNKNOWN', 'Naməlum müştəri', 'Naməlum', NULL, NULL)
ON CONFLICT (customer_id) DO NOTHING;

INSERT INTO dim_product (product_id, title, category, list_price)
VALUES ('UNKNOWN', 'Naməlum kitab', 'Naməlum', NULL)
ON CONFLICT (product_id) DO NOTHING;
