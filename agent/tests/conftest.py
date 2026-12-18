"""Shared fixtures.

Tests run against a throwaway PostgreSQL 18 started by pytest-postgresql. Its
template database gets the real roles and schemas (deploy/postgres/init.sql)
and the management tables (tests/sql/management.sql), and every test that asks
for ``postgresql`` gets a fresh copy of it.
"""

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
