import os
from pathlib import Path

import psycopg

DEFAULT_URL = "postgresql://bookstore:bookstore@localhost:5433/bookstore"
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_URL))


def create_schema(conn):
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
