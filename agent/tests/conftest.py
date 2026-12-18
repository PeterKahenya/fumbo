"""Shared fixtures.

Tests run against a throwaway PostgreSQL 18 started by pytest-postgresql. Its
template database gets the real roles and schemas (deploy/postgres/init.sql)
and the management tables (tests/sql/management.sql), and every test that asks
for ``postgresql`` gets a fresh copy of it.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import TupleRow
from pytest_postgresql import factories

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[1]
INIT_SQL = REPO_ROOT / "deploy" / "postgres" / "init.sql"
MANAGEMENT_SQL = TESTS_DIR / "sql" / "management.sql"

# `main` builds the Celery app from the environment when it is imported. These stand-ins
# let tests import it; tests that care about settings build their own `Settings`.
TEST_ENVIRONMENT = {
    "ENVIRONMENT": "test",
    "AGENT_DATABASE_URL": "postgresql+psycopg://fumbo_agent@localhost:5432/fumbo",
    "READER_DATABASE_URL": "postgresql+psycopg://fumbo_reader@localhost:5432/fumbo",
    "REDIS_URL": "redis://localhost:6379/15",
    "EXTRACTION_MODEL": "fake:tests/fixtures/models/two-turns.json",
    "FILES_ROOT": "/srv/fumbo/files",
}
for _name, _value in TEST_ENVIRONMENT.items():
    os.environ.setdefault(_name, _value)

postgresql_proc = factories.postgresql_proc(load=[INIT_SQL, MANAGEMENT_SQL])
postgresql = factories.postgresql("postgresql_proc")

type Connection = psycopg.Connection[TupleRow]
type ConnectAs = Callable[[str], Connection]


@pytest.fixture
def connect_as(postgresql: Connection) -> Iterator[ConnectAs]:
    """Open autocommit connections to the test database as one of Fumbo's roles."""
    opened: list[Connection] = []
    info = postgresql.info

    def _connect(role: str) -> Connection:
        conn = psycopg.connect(
            host=info.host, port=info.port, dbname=info.dbname, user=role, autocommit=True
        )
        opened.append(conn)
        return conn

    yield _connect
    for conn in opened:
        conn.close()


def database_url(postgresql: Connection, role: str) -> str:
    """Return a SQLAlchemy URL for the test database, connecting as `role`."""
    info = postgresql.info
    return f"postgresql+psycopg://{role}@{info.host}:{info.port}/{info.dbname}"
