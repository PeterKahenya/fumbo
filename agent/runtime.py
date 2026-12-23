"""What the agent's tasks work with, and units of work whose side effects wait for commit.

A task gets a `Runtime`: the settings, the database, a publisher for live run events
and a sender for Celery tasks. Inside `unit_of_work`, publishing and sending are
held back until the transaction commits, so a viewer never sees an event that was
rolled back and a task is never sent for a row that doesn't exist.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import redis
from celery import Celery, current_app
from langchain_core.language_models import BaseChatModel
from sqlalchemy import Connection

from config import Settings, load_settings
from database import Database, ManagementTables, open_database
from graph.model import make_model
from mail import Mailer, SmtpMailer
from sources.convert import Converter, DocumentConverter
from sources.fetch import FetchedPage, PageFetcher

logger = logging.getLogger(__name__)


class Publisher(Protocol):
    """Publishes a message to live viewers on a channel."""

    def publish(self, channel: str, message: str) -> None:
        """Publish `message` on `channel`."""


class Sender(Protocol):
    """Sends a Celery task by name."""

    def send(self, name: str, *args: str) -> None:
        """Send the task called `name` with string arguments."""


class Fetcher(Protocol):
    """Fetches a web page."""

    def fetch(self, url: str) -> FetchedPage:
        """Return the page at `url`, or raise a `SourceError`."""


class RedisPublisher:
    """Publish on Redis pub/sub. A failure is logged, never raised.

    Events are stored before they're published, and a viewer that misses one reads
    it from the backlog when it reconnects, so a Redis outage mustn't fail a run.
    """

    def __init__(self, client: redis.Redis) -> None:
        """Wrap a Redis client."""
        self._client = client

    def publish(self, channel: str, message: str) -> None:
        """Publish `message` on `channel`, logging rather than raising if Redis is down."""
        try:
            self._client.publish(channel, message)
        except redis.RedisError as e:
            logger.warning("Couldn't publish on %s: %s", channel, e)


class CelerySender:
    """Send tasks through a Celery application's broker."""

    def __init__(self, app: Celery) -> None:
        """Wrap a Celery application."""
        self._app = app

    def send(self, name: str, *args: str) -> None:
        """Send the task called `name`; Celery routes it to its queue."""
        self._app.send_task(name, args=list(args))


@dataclass(frozen=True)
class Runtime:
    """Everything a task needs: settings, database, Redis, and senders for events, tasks, email."""

    settings: Settings
    database: Database
    publisher: Publisher
    sender: Sender
    mailer: Mailer
    redis: redis.Redis
    """For small pieces of shared state, such as when the watched folder was last scanned."""
    model: BaseChatModel
    """The extraction agent's model."""
    fetcher: Fetcher
    converter: Converter
    redis_prefix: str = "fumbo"
    """Prefixes every Redis key the agent keeps, so tests can each use their own."""


@dataclass
class Work:
    """One database transaction, with publishing and sending held back until it commits."""

    connection: Connection
    tables: ManagementTables
    _publisher: Publisher
    _sender: Sender
    _actions: list[Callable[[], None]] = field(default_factory=list)
    locked_at: datetime | None = None
    """When the transaction got the data store lock; set by `crud.locks`."""

    @property
    def changed_at(self) -> datetime:
        """The one time stamped on everything this transaction changes in the data store.

        PostgreSQL's `now()` is when a transaction began, which can be before a change
        that it then waited for. A rollback relies on times being in the order in which
        changes were made, so this is a time at which the lock was already held.

        Raises:
            RuntimeError: If the transaction hasn't locked the data store.
        """
        if self.locked_at is None:
            raise RuntimeError("The data store must be locked before it is changed.")
        return self.locked_at

    def publish(self, channel: str, message: str) -> None:
        """Publish `message` on `channel` once the transaction commits."""
        self._actions.append(lambda: self._publisher.publish(channel, message))

    def send(self, name: str, *args: str) -> None:
        """Send the task called `name` once the transaction commits."""
        self._actions.append(lambda: self._sender.send(name, *args))


@contextmanager
def unit_of_work(runtime: Runtime) -> Iterator[Work]:
    """Open a transaction as `fumbo_agent`; after it commits, publish and send what it queued.

    If the block raises, the transaction rolls back and nothing is published or sent.

    Args:
        runtime: The runtime whose database, publisher and sender to use.

    Yields:
        The unit of work, holding the connection and the management tables.
    """
    database = runtime.database
    with database.engine.begin() as connection:
        work = Work(connection, database.tables, runtime.publisher, runtime.sender)
        yield work
    for action in work._actions:
        action()


# --- The worker's runtime ------------------------------------------------------------------

_installed: Runtime | None = None


def install_runtime(runtime: Runtime | None) -> None:
    """Use `runtime` for every task in this process, or `None` to build it again on next use."""
    global _installed
    _installed = runtime


def worker_runtime() -> Runtime:
    """Return this process's runtime, building it from the environment on first use.

    It's built lazily so each forked worker process opens its own connections.
    """
    runtime = _installed
    if runtime is None:
        settings = load_settings()
        client = redis.Redis.from_url(str(settings.redis_url))
        runtime = Runtime(
            settings=settings,
            database=open_database(settings),
            publisher=RedisPublisher(client),
            sender=CelerySender(current_app),
            mailer=SmtpMailer(settings),
            redis=client,
            model=make_model(settings.extraction_model, settings.environment),
            fetcher=PageFetcher(),
            converter=DocumentConverter(),
        )
        install_runtime(runtime)
    return runtime
