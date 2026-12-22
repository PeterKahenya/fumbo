"""PostgreSQL advisory locks, each in its own namespace so their keys never collide."""

from uuid import UUID

from sqlalchemy import Connection, func, literal, select

DISPATCH_NAMESPACE = 1  # serialises dispatches of one task (§5.3)
DATA_STORE_NAMESPACE = 2  # structure changes exclusive, row writes shared (§5.3)
CHECKPOINTS_NAMESPACE = 3  # setting up the checkpoint tables
DATA_STORE_KEY = 0


def lock_dispatch(connection: Connection, task_id: UUID) -> None:
    """Wait for, then hold until commit, the lock that serialises dispatches of one task."""
    connection.execute(
        select(func.pg_advisory_xact_lock(literal(DISPATCH_NAMESPACE), func.hashtext(str(task_id))))
    )


def lock_structure(connection: Connection) -> None:
    """Hold, until commit, the data store lock exclusively: no row write runs meanwhile."""
    connection.execute(
        select(func.pg_advisory_xact_lock(literal(DATA_STORE_NAMESPACE), literal(DATA_STORE_KEY)))
    )


def lock_rows(connection: Connection) -> None:
    """Hold, until commit, the data store lock shared: waits for structure changes only."""
    connection.execute(
        select(
            func.pg_advisory_xact_lock_shared(
                literal(DATA_STORE_NAMESPACE), literal(DATA_STORE_KEY)
            )
        )
    )
