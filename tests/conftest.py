import os

import pytest
from docker.errors import DockerException
from testcontainers.community.postgres import PostgresContainer

from pipeline.db import connect


@pytest.fixture(scope="session")
def postgres_url():
    try:
        container = PostgresContainer("postgres:16", driver=None)
        container.start()
    except DockerException:
        if os.environ.get("CI"):
            raise
        pytest.skip("Docker is not running, database tests skipped")
    yield container.get_connection_url()
    container.stop()


@pytest.fixture
def database(postgres_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    with connect() as conn:
        conn.execute("DROP TABLE IF EXISTS fact_orders, rejected_orders, load_log, dim_date, dim_product, dim_customer CASCADE")
    return postgres_url
