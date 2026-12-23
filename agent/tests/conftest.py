"""Shared fixtures.

Tests run against a throwaway PostgreSQL 18 started by pytest-postgresql. Its
template database gets the real roles and schemas (deploy/postgres/init.sql)
and the management tables from the service's own migrations, and every test that
asks for ``postgresql`` gets a fresh copy of it.
"""

import logging
import os
import subprocess
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
import redis
from psycopg.rows import TupleRow
from pytest_postgresql import factories

from config import Settings
from database import Database, open_database
from graph.checkpoints import prepare_checkpoints
from graph.model import make_model
from runtime import Runtime
from sources.convert import DocumentConverter
from tests.doubles import FakeFetcher, RecordingMailer, RecordingPublisher, RecordingSender

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[1]
INIT_SQL = REPO_ROOT / "deploy" / "postgres" / "init.sql"
SERVICE_DIR = REPO_ROOT / "service"
TWO_TURNS_MODEL = f"fake:{TESTS_DIR / 'fixtures' / 'models' / 'two-turns.json'}"

# `main` builds the Celery app from the environment when it is imported. These stand-ins
# let tests import it, and replace anything exported in the developer's shell so the
# tests see the same values everywhere. Tests that need a database use `settings`.
TEST_ENVIRONMENT = {
    "ENVIRONMENT": "test",
    "AGENT_DATABASE_URL": "postgresql+psycopg://fumbo_agent@localhost:5432/fumbo",
    "READER_DATABASE_URL": "postgresql+psycopg://fumbo_reader@localhost:5432/fumbo",
    "REDIS_URL": "redis://localhost:6379/15",
    "EXTRACTION_MODEL": TWO_TURNS_MODEL,
    "FILES_ROOT": "/srv/fumbo/files",
    "SMTP_HOST": "localhost",
    "SMTP_PORT": "1025",
    "EMAIL_FROM": "fumbo@localhost",
    "PUBLIC_BASE_URL": "http://localhost:3000",
}
os.environ.update(TEST_ENVIRONMENT)

RATES_URL = "https://example.com/rates"
RATES_CSV = "Date,Currency,KES\n2026-12-14,USD,129.33\n2026-12-15,USD,129.41\n"


def _migrate(host: str, port: int, user: str, dbname: str, **_: object) -> None:
    """Create the management tables as a deployment does, in the service's own environment."""
    environment = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"}
    environment["MIGRATION_DATABASE_URL"] = (
        f"postgresql+psycopg://fumbo_owner@{host}:{port}/{dbname}"
    )
    subprocess.run(
        ["uv", "run", "--locked", "alembic", "upgrade", "head"],  # noqa: S607 - uv is on the PATH
        cwd=SERVICE_DIR,
        env=environment,
        check=True,
    )


def _create_checkpoint_tables(host: str, port: int, user: str, dbname: str, **_: object) -> None:
    prepare_checkpoints(f"postgresql://fumbo_agent@{host}:{port}/{dbname}")


postgresql_proc = factories.postgresql_proc(load=[INIT_SQL, _migrate, _create_checkpoint_tables])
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
def settings(postgresql: Connection, tmp_path: Path) -> Settings:
    """Settings that point at this test's database, with the two-turn scripted model."""
    return Settings.model_validate(
        {
            "environment": "test",
            "agent_database_url": database_url(postgresql, "fumbo_agent"),
            "reader_database_url": database_url(postgresql, "fumbo_reader"),
            "redis_url": TEST_ENVIRONMENT["REDIS_URL"],
            "extraction_model": TWO_TURNS_MODEL,
            "files_root": tmp_path / "files",
            "smtp_host": TEST_ENVIRONMENT["SMTP_HOST"],
            "smtp_port": TEST_ENVIRONMENT["SMTP_PORT"],
            "email_from": TEST_ENVIRONMENT["EMAIL_FROM"],
            "public_base_url": TEST_ENVIRONMENT["PUBLIC_BASE_URL"],
        }
    )


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    """Put the root logger's handlers and level back after a test that reconfigures logging."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers = handlers
    root.setLevel(level)


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    """The agent's engines and reflected management tables for this test's database."""
    opened = open_database(settings)
    yield opened
    opened.dispose()


@pytest.fixture
def publisher() -> RecordingPublisher:
    """Records what would be published to Redis."""
    return RecordingPublisher()


@pytest.fixture
def sender() -> RecordingSender:
    """Records the Celery tasks that would be sent."""
    return RecordingSender()


@pytest.fixture
def mailer() -> RecordingMailer:
    """Records the emails that would be sent."""
    return RecordingMailer()


@pytest.fixture
def fetcher() -> FakeFetcher:
    """Serves web pages from memory, with one CSV of rates to start with."""
    fake = FakeFetcher()
    fake.serve(RATES_URL, RATES_CSV)
    return fake


@pytest.fixture
def redis_client() -> Iterator[redis.Redis]:
    """A client for the test Redis database."""
    client = redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"])
    yield client
    client.close()


@pytest.fixture
def redis_prefix(redis_client: redis.Redis) -> Iterator[str]:
    """A key prefix of this test's own, whose keys are deleted afterwards."""
    prefix = f"fumbo-test-{uuid.uuid4().hex}"
    yield prefix
    for key in redis_client.scan_iter(f"{prefix}:*"):
        redis_client.delete(key)


@pytest.fixture
def runtime(
    settings: Settings,
    database: Database,
    publisher: RecordingPublisher,
    sender: RecordingSender,
    mailer: RecordingMailer,
    fetcher: FakeFetcher,
    redis_client: redis.Redis,
    redis_prefix: str,
) -> Runtime:
    """Everything a task needs: the broker, live events and email are recorders."""
    return Runtime(
        settings=settings,
        database=database,
        publisher=publisher,
        sender=sender,
        mailer=mailer,
        redis=redis_client,
        model=make_model(settings.extraction_model, settings.environment),
        fetcher=fetcher,
        converter=DocumentConverter(),
        redis_prefix=redis_prefix,
    )
