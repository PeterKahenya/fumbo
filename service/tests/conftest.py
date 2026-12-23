"""Shared fixtures.

Tests run against a throwaway PostgreSQL 18 started by pytest-postgresql. Its template
database gets the real roles and schemas (deploy/postgres/init.sql) and the migrations, and
every test that asks for `postgresql` gets a fresh copy of it. The service connects as its
own roles, and Redis is the one Compose runs, with keys of each test's own.
"""

import asyncio
import logging
import os
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import psycopg
import pytest
import redis
from alembic.config import Config
from fastapi import FastAPI
from psycopg import ConnectionInfo
from psycopg.rows import TupleRow
from pytest_postgresql import factories

from alembic import command
from config import Settings
from security import create_token, hash_password
from seed import EXPLORER, GRANTED_EXPLORER, World, build_world
from tests.doubles import ListeningModel, RecordingSender

REPO_ROOT = Path(__file__).resolve().parents[2]
INIT_SQL = REPO_ROOT / "deploy" / "postgres" / "init.sql"

# `main` builds the app from the environment when it is imported. These stand-ins let tests
# import it, and replace anything exported in the developer's shell. Tests use `settings`.
TEST_ENVIRONMENT = {
    "ENVIRONMENT": "test",
    "SERVICE_DATABASE_URL": "postgresql+psycopg://fumbo_service@localhost:5432/fumbo",
    "READER_DATABASE_URL": "postgresql+psycopg://fumbo_reader@localhost:5432/fumbo",
    "REDIS_URL": "redis://localhost:6379/15",
    "FILES_ROOT": "/tmp/fumbo-tests-use-their-own",  # noqa: S108 - never written to
    "JWT_SECRET": "a-secret-that-only-the-tests-use-0123456789",
    "PUBLIC_BASE_URL": "https://fumbo.example.com",
    "ASSISTANT_MODEL": f"fake:{REPO_ROOT / 'service/tests/fixtures/models/silent.json'}",
}
os.environ.update(TEST_ENVIRONMENT)

from main import create_app  # noqa: E402 - needs the environment above

PASSWORD = "correct horse battery staple"
PASSWORD_HASH = hash_password(PASSWORD)  # once, because it is slow
ORIGIN = TEST_ENVIRONMENT["PUBLIC_BASE_URL"]


def alembic_config(info: ConnectionInfo) -> Config:
    """Configure Alembic for a database, connecting as the owner of the management schema."""
    return _alembic_config(info.host, info.port, info.dbname)


def _alembic_config(host: str, port: int, dbname: str) -> Config:
    config = Config(REPO_ROOT / "service" / "alembic.ini")
    config.attributes["url"] = f"postgresql+psycopg://fumbo_owner@{host}:{port}/{dbname}"
    return config


def _migrate(host: str, port: int, user: str, dbname: str, **_: object) -> None:
    command.upgrade(_alembic_config(host, port, dbname), "head")


postgresql_proc = factories.postgresql_proc(load=[INIT_SQL, _migrate])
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


async def wait_until_blocked(postgresql: Connection) -> None:
    """Wait until another connection to the test database is waiting for a lock."""
    async with asyncio.timeout(5):
        while True:
            row = postgresql.execute(
                "SELECT count(*) FROM pg_locks WHERE NOT granted"
                " AND pid IN (SELECT pid FROM pg_stat_activity WHERE datname = current_database())"
            ).fetchone()
            if row != (0,):
                return
            await asyncio.sleep(0.01)


@pytest.fixture
def redis_prefix() -> Iterator[str]:
    """A key prefix of this test's own, whose keys are deleted afterwards."""
    prefix = f"fumbo-test-{uuid.uuid4().hex}"
    yield prefix
    with redis.Redis.from_url(TEST_ENVIRONMENT["REDIS_URL"]) as client:
        for key in client.scan_iter(f"{prefix}:*"):
            client.delete(key)


@pytest.fixture
def files_root(tmp_path: Path) -> Path:
    """This test's own file storage."""
    root = tmp_path / "files"
    root.mkdir()
    return root


@pytest.fixture
def settings(postgresql: Connection, files_root: Path) -> Settings:
    """Settings that point at this test's database and file storage."""
    return Settings.model_validate(
        {
            "environment": "test",
            "service_database_url": database_url(postgresql, "fumbo_service"),
            "reader_database_url": database_url(postgresql, "fumbo_reader"),
            "redis_url": TEST_ENVIRONMENT["REDIS_URL"],
            "files_root": files_root,
            "jwt_secret": TEST_ENVIRONMENT["JWT_SECRET"],
            "public_base_url": ORIGIN,
            "assistant_model": TEST_ENVIRONMENT["ASSISTANT_MODEL"],
        }
    )


@pytest.fixture
def sender() -> RecordingSender:
    """Records the Celery tasks that would be sent."""
    return RecordingSender()


@pytest.fixture
def assistant() -> ListeningModel:
    """The language model. It has nothing to say until a test scripts it."""
    return ListeningModel()


@pytest.fixture
async def app(
    settings: Settings, sender: RecordingSender, assistant: ListeningModel, redis_prefix: str
) -> AsyncIterator[FastAPI]:
    """The service, on this test's database, with a recorder in place of the broker."""
    built = create_app(settings, sender=sender, assistant=assistant, redis_prefix=redis_prefix)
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


@dataclass(frozen=True)
class Person:
    """Someone who can sign in to the test's service."""

    id: uuid.UUID
    email: str
    role: str


type AddPerson = Callable[..., Person]


@pytest.fixture
def add_person(postgresql: Connection) -> AddPerson:
    """Add a user whose password is `PASSWORD`."""

    def _add(
        role: str = "explorer",
        *,
        email: str | None = None,
        name: str | None = None,
        is_active: bool = True,
        must_change_password: bool = False,
    ) -> Person:
        email = email or f"{role}-{uuid.uuid4().hex[:8]}@example.com"
        row = postgresql.execute(
            "INSERT INTO management.users"
            " (email, name, password_hash, role, is_active, must_change_password)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            [email, name, PASSWORD_HASH, role, is_active, must_change_password],
        ).fetchone()
        postgresql.commit()
        assert row is not None
        return Person(row[0], email, role)

    return _add


def sign_in(client: httpx.AsyncClient, person: Person, version: int = 1) -> None:
    """Give a browser a session, without the cost of checking a password."""
    token = create_token(person.id, version, TEST_ENVIRONMENT["JWT_SECRET"])
    client.cookies.set("fumbo_session", token)


@pytest.fixture
async def superuser(app: FastAPI, add_person: AddPerson) -> AsyncIterator[httpx.AsyncClient]:
    """A browser signed in as the superuser."""
    async with make_client(app) as opened:
        sign_in(opened, add_person("superuser", email="root@example.com"))
        yield opened


@pytest.fixture
async def admin(app: FastAPI, add_person: AddPerson) -> AsyncIterator[httpx.AsyncClient]:
    """A browser signed in as an admin."""
    async with make_client(app) as opened:
        sign_in(opened, add_person("admin", email="admin@example.com"))
        yield opened


@pytest.fixture
async def explorer(app: FastAPI, add_person: AddPerson) -> AsyncIterator[httpx.AsyncClient]:
    """A browser signed in as an explorer."""
    async with make_client(app) as opened:
        sign_in(opened, add_person("explorer", email="explorer@example.com"))
        yield opened


@pytest.fixture
def world(postgresql: Connection, files_root: Path) -> World:
    """The seed world, built in this test's database. Everyone's password is `PASSWORD`."""
    return build_world(
        owner_url=database_url(postgresql, "fumbo_owner"),
        agent_url=database_url(postgresql, "fumbo_agent"),
        files_root=files_root,
        password_hash=PASSWORD_HASH,
    )


@pytest.fixture
async def with_access(app: FastAPI, world: World) -> AsyncIterator[httpx.AsyncClient]:
    """A browser signed in as the explorer who may see Domestic debt."""
    async with make_client(app) as opened:
        sign_in(opened, Person(world.people[GRANTED_EXPLORER], GRANTED_EXPLORER, "explorer"))
        yield opened


@pytest.fixture
async def without_access(app: FastAPI, world: World) -> AsyncIterator[httpx.AsyncClient]:
    """A browser signed in as an explorer who sees only what every explorer can."""
    async with make_client(app) as opened:
        sign_in(opened, Person(world.people[EXPLORER], EXPLORER, "explorer"))
        yield opened


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    """Put the root logger's handlers and level back after a test that reconfigures logging."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers, root.level = handlers, level
