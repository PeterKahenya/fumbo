"""The agent's checkpoints in the `langgraph` schema (architecture §4.1, §5.4)."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, LiteralString

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from crud.locks import CHECKPOINTS_NAMESPACE

SETUP_WAIT_SECONDS = 0.2

type _Connection = psycopg.Connection[DictRow]


@contextmanager
def open_checkpointer(database_url: str) -> Iterator[PostgresSaver]:
    """Open the checkpointer a run saves its progress in.

    Its connections are checked before use, because a run can wait minutes for its
    model between two of them.

    Args:
        database_url: The agent's own database URL.

    Yields:
        The checkpointer, whose thread IDs are run IDs.
    """
    with ConnectionPool(
        _libpq_url(database_url),
        connection_class=psycopg.Connection[DictRow],
        kwargs=_connection_options(),
        min_size=1,
        max_size=2,
        check=ConnectionPool.check_connection,
    ) as pool:
        yield PostgresSaver(pool)


def prepare_checkpoints(database_url: str) -> None:
    """Create or upgrade the checkpoint tables, one worker at a time.

    Waiting is done by trying again rather than by blocking on the lock: the set-up
    builds indexes concurrently, which would wait for the blocked session in turn.
    """
    with psycopg.Connection[DictRow].connect(
        _libpq_url(database_url), **_connection_options()
    ) as connection:
        lock = "SELECT pg_try_advisory_lock(%s, 0) AS locked"
        while not _one(connection, lock)["locked"]:
            time.sleep(SETUP_WAIT_SECONDS)
        PostgresSaver(connection).setup()  # closing the session releases the lock


def _one(connection: _Connection, query: LiteralString) -> DictRow:
    row = connection.execute(query, [CHECKPOINTS_NAMESPACE]).fetchone()
    assert row is not None  # noqa: S101 - a SELECT of one function always returns a row
    return row


def _connection_options() -> dict[str, Any]:
    """What `PostgresSaver` needs of a connection, and the schema its tables live in."""
    return {
        "autocommit": True,
        "prepare_threshold": 0,
        "row_factory": dict_row,
        "options": "-c search_path=langgraph",
    }


def _libpq_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
