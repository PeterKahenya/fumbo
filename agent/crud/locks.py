"""PostgreSQL advisory locks, each in its own namespace so their keys never collide.

A transaction that changes the data store takes the data store lock before anything
else, even before reading the schema description. Then it never waits while holding
something that a structure change needs, and what it reads can't change under it.
"""

import logging
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID

import psycopg
from psycopg.errors import DeadlockDetected, LockNotAvailable
from sqlalchemy import Connection, func, literal, select
from sqlalchemy.exc import DBAPIError

from runtime import Work

logger = logging.getLogger(__name__)

DISPATCH_NAMESPACE = 1  # serialises dispatches of one task (§5.3)
DATA_STORE_NAMESPACE = 2  # structure changes exclusive, row writes shared (§5.3)
CHECKPOINTS_NAMESPACE = 3  # setting up the checkpoint tables
DATA_STORE_KEY = 0

LOCK_TIMEOUT_MS = 5000  # never stall dashboards for long behind a waiting ALTER
LOCK_ATTEMPTS = 4
LOCK_RETRY_BACKOFF_SECONDS = 0.5
LOCK_CONFLICTS = (LockNotAvailable, DeadlockDetected)


def lock_dispatch(connection: Connection, task_id: UUID) -> None:
    """Wait for, then hold until commit, the lock that serialises dispatches of one task."""
    connection.execute(
        select(func.pg_advisory_xact_lock(literal(DISPATCH_NAMESPACE), func.hashtext(str(task_id))))
    )


def lock_structure(work: Work, *, timeout: bool = False) -> None:
    """Hold, until commit, the data store lock exclusively: no row write runs meanwhile.

    Args:
        work: The transaction. Its `changed_at` is set once it has the lock.
        timeout: Whether this lock, and every later one in the transaction, may be
            waited for only as long as `LOCK_TIMEOUT_MS`.
    """
    if timeout:
        work.connection.execute(
            select(func.set_config("lock_timeout", f"{int(LOCK_TIMEOUT_MS)}ms", True))
        )
    _lock_data_store(work, func.pg_advisory_xact_lock)


def lock_rows(work: Work) -> None:
    """Hold, until commit, the data store lock shared: waits for structure changes only.

    Args:
        work: The transaction. Its `changed_at` is set once it has the lock.
    """
    _lock_data_store(work, func.pg_advisory_xact_lock_shared)


def _lock_data_store(work: Work, lock: Callable[..., object]) -> None:
    taken: Any = lock(literal(DATA_STORE_NAMESPACE), literal(DATA_STORE_KEY))
    work.connection.execute(select(taken))
    if work.locked_at is None:
        work.locked_at = work.connection.scalar(select(func.clock_timestamp()))


def retry_when_busy[T](attempt: Callable[[], T], *, busy: Exception) -> T:
    """Do something in a transaction of its own, again if another one was in its way.

    Args:
        attempt: Opens the transaction, does the work and commits.
        busy: Raised if every attempt met a lock held too long, or a deadlock.

    Returns:
        What `attempt` returned.
    """
    for number in range(LOCK_ATTEMPTS):
        try:
            return attempt()
        except (DBAPIError, psycopg.Error) as e:
            if not isinstance(e.orig if isinstance(e, DBAPIError) else e, LOCK_CONFLICTS):
                raise
            if number == LOCK_ATTEMPTS - 1:
                raise busy from e
            logger.info("Another transaction is in the way; trying again")
            time.sleep(LOCK_RETRY_BACKOFF_SECONDS * 2**number)
    raise AssertionError("unreachable")  # pragma: no cover
