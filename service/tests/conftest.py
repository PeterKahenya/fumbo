"""Shared fixtures.

Tests run against a throwaway PostgreSQL 18 started by pytest-postgresql. Its template
database gets the real roles and schemas (deploy/postgres/init.sql), and every test that
asks for `postgresql` gets a fresh copy of it. The service connects as its own roles, and
Redis is the one Compose runs, with keys of each test's own.
"""

import logging
import os
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import httpx
import psycopg
import pytest
import redis
from fastapi import FastAPI
from psycopg.rows import TupleRow
from pytest_postgresql import factories

from config import Settings
from tests.doubles import RecordingSender

REPO_ROOT = Path(__file__).resolve().parents[2]
INIT_SQL = REPO_ROOT / "deploy" / "postgres" / "init.sql"

# `main` builds the app from the environment when it is imported. These stand-ins let tests
# import it, and replace anything exported in the developer's shell. Tests use `settings`.
TEST_ENVIRONMENT = {
    "ENVIRONMENT": "test",
    "SERVICE_DATABASE_URL": "postgresql+psycopg://fumbo_service@localhost:5432/fumbo",
    "READER_DATABASE_URL": "postgresql+psycopg://fumbo_reader@localhost:5432/fumbo",
    "REDIS_URL": "redis://localhost:6379/15",
    "JWT_SECRET": "a-secret-that-only-the-tests-use-0123456789",
    "PUBLIC_BASE_URL": "https://fumbo.example.com",
}
os.environ.update(TEST_ENVIRONMENT)

from main import create_app  # noqa: E402 - needs the environment above

ORIGIN = TEST_ENVIRONMENT["PUBLIC_BASE_URL"]

postgresql_proc = factories.postgresql_proc(load=[INIT_SQL])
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


@pytest.fixture
def redis_prefix() -> Iterator[str]:
    """A key prefix of this test's own, whose keys are deleted afterwards."""
    prefix = f"fumbo-test-{uuid.uuid4().hex}"
    yield prefix
    with redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"]) as client:
        for key in client.scan_iter(f"{prefix}:*"):
            client.delete(key)


@pytest.fixture
def settings(postgresql: Connection) -> Settings:
    """Settings that point at this test's database."""
    return Settings.model_validate(
        {
            "environment": "test",
            "service_database_url": database_url(postgresql, "fumbo_service"),
            "reader_database_url": database_url(postgresql, "fumbo_reader"),
            "redis_url": TEST_ENVIRONMENT["REDIS_URL"],
            "jwt_secret": TEST_ENVIRONMENT["JWT_SECRET"],
            "public_base_url": ORIGIN,
        }
    )


@pytest.fixture
def sender() -> RecordingSender:
    """Records the Celery tasks that would be sent."""
    return RecordingSender()


@pytest.fixture
async def app(
    settings: Settings, sender: RecordingSender, redis_prefix: str
) -> AsyncIterator[FastAPI]:
    """The service, on this test's database, with a recorder in place of the broker."""
    built = create_app(settings, sender=sender, redis_prefix=redis_prefix)
    async with built.router.lifespan_context(built):
        yield built


def make_client(app: FastAPI, *, origin: str | None = ORIGIN) -> httpx.AsyncClient:
    """Return a browser of its own: its cookies, and the site's Origin on every request."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url=ORIGIN,
        headers={"Origin": origin} if origin else {},
    )


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """A browser that isn't signed in."""
    async with make_client(app) as opened:
        yield opened


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    """Put the root logger's handlers and level back after a test that reconfigures logging."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers, root.level = handlers, level
